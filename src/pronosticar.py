"""Etapa 3 · El pronóstico oficial: 12 meses hacia adelante con la pareja IA + clásico.

QUÉ HACE, EN PALABRAS SIMPLES
    1. Lee la venta mensual (la que arma preparar_datos.py).
    2. Le pide a Chronos-2 (la IA) los próximos 12 meses, con su rango de incertidumbre.
    3. Calcula el ingenuo estacional: repetir lo que se vendió el mismo mes del año anterior.
    4. El pronóstico oficial es el PROMEDIO de los dos. En la competencia (etapa 2) esta
       pareja se equivocó 17 % en promedio, contra 20 % del mejor modelo solo.
    5. Agrega bandas de confianza de 80 %, 90 % y 95 %: el rango donde debería caer la venta.
    6. Lo compara con la META por país, canal y cada país y canal: cumplimiento esperado,
       rango posible, cuánto falta por mes, probabilidad de llegar al 100 % y la señal
       (Sobre meta · Vigilar · En riesgo), para 3, 6, 9 y 12 meses y confianza 80/90/95 %.
    7. Guarda las tablas para Power BI y un gráfico del total regional.

CÓMO SE USA
    python src/pronosticar.py              # 12 meses desde el último mes cerrado
    python src/pronosticar.py --meses 6    # otro horizonte (de 3 a 12)

CÓMO SE ARMAN LAS BANDAS
    Chronos-2 entrega cuantiles: "hay 10 % de probabilidad de vender menos que esto",
    "90 % de vender menos que esto", etc. Se mide cuánto se aleja cada cuantil de su
    pronóstico central (en %) y esa misma distancia se aplica alrededor del pronóstico
    oficial. En la competencia, la banda de 80 % contuvo la venta real el 90 % de las
    veces: es prudente, prefiere ser un poco ancha antes que quedarse corta.

CÓMO SE DECIDE LA SEÑAL (para un horizonte y una confianza)
    Se suma el pronóstico de los meses del horizonte y se compara con la meta de esos meses.
    Sobre meta   el pronóstico ya llega al 100 % de la meta.
    Vigilar      no llega, pero la meta está dentro del rango posible: con un buen mes se alcanza.
    En riesgo    la meta queda fuera del rango posible: hace falta un plan de acción.
    El rango del acumulado es más angosto que el de un mes, porque los meses altos y bajos se
    compensan. Se calcula suponiendo meses independientes; en la competencia, el error real
    de 6 meses acumulados fue parecido a lo que da este supuesto.

QUÉ ENTREGA
    data/processed/pronostico_oficial.csv   una fila por serie y mes: los últimos 24 meses reales y los
                                            meses pronosticados, con su meta (formato largo, para Power BI)
    data/processed/senales_meta.csv         una fila por serie, horizonte y confianza: la tabla de señales
    data/processed/pronostico_powerbi.xlsx  las dos tablas en un Excel (hojas Pronostico y Senales):
                                            es el que lee Power BI, sin problemas de coma o punto decimal
    figuras/pronostico_total.png            historia + pronóstico + bandas del total regional
"""
import argparse
import math
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "data" / "processed" / "ventas_mensuales.csv"            # total y categorías
DATOS_PC = RAIZ / "data" / "processed" / "ventas_pais_canal.csv"       # país, canal, país | canal
VIGENTE = RAIZ / "data" / "vigente" / "MedSur_Regional.xlsx"
EXCEL = VIGENTE if VIGENTE.exists() else RAIZ / "data" / "raw" / "MedSur_Regional_2024_2026.xlsx"
SALIDA = RAIZ / "data" / "processed" / "pronostico_oficial.csv"
SAL_SEN = RAIZ / "data" / "processed" / "senales_meta.csv"
SAL_PBI = RAIZ / "data" / "processed" / "pronostico_powerbi.xlsx"   # las dos tablas, listas para Power BI
FIG = RAIZ / "figuras" / "pronostico_total.png"

# Cuantiles que se le piden a Chronos-2: 0.5 es el centro; los otros arman las bandas
#   80 % de confianza = entre 0.10 y 0.90 · 90 % = entre 0.05 y 0.95 · 95 % = entre 0.025 y 0.975
CUANTILES = [0.025, 0.05, 0.1, 0.5, 0.9, 0.95, 0.975]
BANDAS = {80: (0.1, 0.9), 90: (0.05, 0.95), 95: (0.025, 0.975)}
Z = {80: 1.2816, 90: 1.6449, 95: 1.96}       # cuántas "desviaciones" abarca cada nivel de confianza
HORIZONTES = [3, 6, 9, 12]
CATEGORIAS = ["Curación", "Diagnóstico", "Infusión", "Inyección", "Protección"]
PAISES = ["Chile", "Perú", "Argentina"]
CANALES = ["Directo", "Distribuidor", "Compra pública"]


def chronos_cuantiles(ventas: pd.DataFrame, meses: int) -> pd.DataFrame:
    """Le pide a Chronos-2 los próximos meses de cada serie. Devuelve serie, mes y un número por cuantil."""
    from chronos import Chronos2Pipeline   # se importa aquí para que el error sea claro si falta

    print("Cargando Chronos-2 (ya descargado en tu PC; tarda unos segundos)…")
    modelo = Chronos2Pipeline.from_pretrained("amazon/chronos-2", device_map="cpu")
    pron = modelo.predict_df(
        ventas.rename(columns={"serie": "item_id", "mes": "timestamp", "venta_usd": "target"}),
        prediction_length=meses,
        quantile_levels=CUANTILES,
    )
    pron = pron.rename(columns={"item_id": "serie", "timestamp": "mes"})
    pron.columns = [str(c) for c in pron.columns]          # los cuantiles llegan como texto "0.1"
    return pron[["serie", "mes"] + [str(q) for q in CUANTILES]]


def ingenuo_estacional(ventas: pd.DataFrame, meses: int) -> pd.DataFrame:
    """Repite lo que se vendió el mismo mes del año anterior (como un BUSCARV a 12 meses atrás)."""
    ultimo = ventas["mes"].max()
    futuros = pd.date_range(ultimo + pd.offsets.MonthBegin(1), periods=meses, freq="MS")
    hace_un_anio = ventas.assign(mes=ventas["mes"] + pd.DateOffset(years=1))
    return (hace_un_anio[hace_un_anio["mes"].isin(futuros)]
            .rename(columns={"venta_usd": "ingenuo"})[["serie", "mes", "ingenuo"]])


def dimensiones(serie: str) -> dict:
    """Etiquetas para filtrar en Power BI: nivel, país, canal y categoría de cada serie."""
    if serie == "Total regional":
        return {"nivel": "Región", "pais": "Todos", "canal": "Todos", "categoria": "Todas"}
    if serie in CATEGORIAS:
        return {"nivel": "Categoría", "pais": "Todos", "canal": "Todos", "categoria": serie}
    if serie in PAISES:
        return {"nivel": "País", "pais": serie, "canal": "Todos", "categoria": "Todas"}
    if serie in CANALES:
        return {"nivel": "Canal", "pais": "Todos", "canal": serie, "categoria": "Todas"}
    pais, canal = serie.split(" | ")
    return {"nivel": "País y canal", "pais": pais, "canal": canal, "categoria": "Todas"}


def metas_mensuales() -> pd.DataFrame:
    """La meta de cada mes para el total, cada país, cada canal y cada país y canal."""
    m = pd.read_excel(EXCEL, "Metas")
    m["mes"] = pd.to_datetime(m["Mes"])
    m["País | Canal"] = m["País"] + " | " + m["Canal"]
    partes = [m.groupby("mes")["Meta venta (USD)"].sum().rename("Total regional").to_frame()]
    for columna in ["País", "Canal", "País | Canal"]:
        partes.append(m.pivot_table(index="mes", columns=columna, values="Meta venta (USD)", aggfunc="sum"))
    ancho = pd.concat(partes, axis=1)
    return (ancho.reset_index(names="mes").melt(id_vars="mes", var_name="serie", value_name="meta"))


def prob_llegar(pron: float, meta: float, sigma: float) -> float:
    """Probabilidad de que la venta real supere la meta (curva normal alrededor del pronóstico)."""
    if sigma <= 0:
        return 1.0 if pron >= meta else 0.0
    z = (meta - pron) / sigma
    return 0.5 * (1 - math.erf(z / math.sqrt(2)))


def senales(tabla: pd.DataFrame) -> pd.DataFrame:
    """La tabla "¿Quién llega a la meta?": una fila por serie, horizonte y nivel de confianza."""
    filas = []
    con_meta = tabla[tabla["meta"].notna() & (tabla["tipo"] == "Pronóstico")]
    for serie, g in con_meta.groupby("serie"):
        g = g.sort_values("mes")
        for h in [x for x in HORIZONTES if x <= len(g)]:
            tramo = g.head(h)
            pron, meta = tramo["pronostico"].sum(), tramo["meta"].sum()
            sigma = math.sqrt((tramo["sigma"] ** 2).sum())     # los meses altos y bajos se compensan
            prob = prob_llegar(pron, meta, sigma)
            de_10 = round(prob * 10)
            texto = ("probable" if de_10 >= 6 else "posible" if de_10 >= 3 else "difícil")
            veces = "menos de 1 de cada 10 veces" if de_10 == 0 else f"{de_10} de cada 10 veces"
            for nivel, z in Z.items():
                bajo, alto = max(0.0, pron - z * sigma), pron + z * sigma    # no se puede vender menos que cero
                senal = "Sobre meta" if pron >= meta else ("Vigilar" if alto >= meta else "En riesgo")
                filas.append({"serie": serie, **dimensiones(serie), "horizonte": h, "confianza": nivel,
                              "desde": tramo["mes"].min(), "hasta": tramo["mes"].max(),
                              "pronostico": round(pron, 2), "meta": round(meta, 2),
                              "cumplimiento": round(pron / meta, 4),
                              "cumpl_bajo": round(bajo / meta, 4), "cumpl_alto": round(alto / meta, 4),
                              "falta_por_mes": round((meta - pron) / h, 2),
                              "prob_100": round(prob, 4),
                              "prob_texto": f"llega {veces} · {texto}",
                              "senal": senal,
                              "orden_senal": {"En riesgo": 1, "Vigilar": 2, "Sobre meta": 3}[senal]})
    return pd.DataFrame(filas)


def pronosticar(meses: int = 12) -> pd.DataFrame:
    # Paso 1 · La historia de ventas
    ventas = pd.concat([pd.read_csv(DATOS, parse_dates=["mes"]),
                        pd.read_csv(DATOS_PC, parse_dates=["mes"])], ignore_index=True)
    corte = ventas["mes"].max()
    print(f"Historia: {ventas['mes'].min():%b %Y} a {corte:%b %Y} · {ventas['serie'].nunique()} series · "
          f"pronóstico: {meses} meses.")

    # Pasos 2 y 3 · Los dos integrantes del equipo
    ia = chronos_cuantiles(ventas, meses)
    ia["mes"] = pd.to_datetime(ia["mes"])
    tabla = ia.merge(ingenuo_estacional(ventas, meses), on=["serie", "mes"])

    # Paso 4 · El pronóstico oficial = promedio de la IA (su centro, 0.5) y el ingenuo
    tabla["chronos"] = tabla["0.5"]
    tabla["pronostico"] = (tabla["chronos"] + tabla["ingenuo"]) / 2

    # Paso 5 · Bandas: la distancia en % de cada cuantil de Chronos, aplicada al pronóstico oficial.
    #   Si el centro de Chronos es cero (meses sin licitaciones), se usa la distancia típica de esa serie.
    for q in [str(c) for c in CUANTILES if c != 0.5]:
        r = (tabla[q] / tabla["0.5"]).where(tabla["0.5"] > 0)
        tabla[f"r_{q}"] = r.fillna(r.groupby(tabla["serie"]).transform("median")).fillna(1)
    for nivel, (q_bajo, q_alto) in BANDAS.items():
        tabla[f"bajo_{nivel}"] = (tabla["pronostico"] * tabla[f"r_{q_bajo}"]).clip(lower=0)
        tabla[f"alto_{nivel}"] = tabla["pronostico"] * tabla[f"r_{q_alto}"]
    #   "sigma": cuánto se suele mover un mes alrededor del pronóstico (sale de la banda de 80 %)
    tabla["sigma"] = tabla["pronostico"] * (tabla["r_0.9"] - tabla["r_0.1"]) / (2 * Z[80])

    # Paso 5b · La meta de cada mes (solo existe para el total, país, canal y país | canal)
    tabla = tabla.merge(metas_mensuales(), on=["serie", "mes"], how="left")

    # Paso 6 · Ordenar y dejar solo lo que necesita Power BI
    tabla["meses_adelante"] = ((tabla["mes"].dt.year - corte.year) * 12
                               + tabla["mes"].dt.month - corte.month)
    tabla["ultimo_mes_real"] = corte

    # Paso 7 · Sumar los últimos 24 meses reales (con su meta), para dibujar historia y pronóstico juntos
    historia = ventas[ventas["mes"] > corte - pd.DateOffset(months=24)].rename(columns={"venta_usd": "real"})
    historia = historia.merge(metas_mensuales(), on=["serie", "mes"], how="left")
    historia["meses_adelante"] = ((historia["mes"].dt.year - corte.year) * 12
                                  + historia["mes"].dt.month - corte.month)       # 0 o negativo = pasado
    historia["ultimo_mes_real"] = corte
    tabla = pd.concat([historia, tabla], ignore_index=True)
    tabla["tipo"] = tabla["meses_adelante"].map(lambda m: "Real" if m <= 0 else "Pronóstico")
    dims = tabla["serie"].map(dimensiones).apply(pd.Series)
    tabla = pd.concat([tabla, dims], axis=1)
    numeros = ["real", "pronostico", "bajo_80", "alto_80", "bajo_90", "alto_90", "bajo_95", "alto_95",
               "meta", "chronos", "ingenuo", "sigma"]
    columnas = ["serie", "nivel", "pais", "canal", "categoria", "tipo", "mes", "meses_adelante"] + numeros + ["ultimo_mes_real"]
    tabla = tabla[columnas].sort_values(["serie", "mes"]).reset_index(drop=True)
    tabla[numeros] = tabla[numeros].round(2)
    return tabla, ventas


def graficar(tabla: pd.DataFrame, ventas: pd.DataFrame) -> None:
    """Historia del total regional, el pronóstico oficial y sus tres bandas."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    hist = ventas[ventas["serie"] == "Total regional"]
    pron = tabla[(tabla["serie"] == "Total regional") & (tabla["tipo"] == "Pronóstico")]
    fig, ax = plt.subplots(figsize=(11, 5))
    for nivel, alfa in [(95, 0.12), (90, 0.18), (80, 0.28)]:
        ax.fill_between(pron["mes"], pron[f"bajo_{nivel}"] / 1e3, pron[f"alto_{nivel}"] / 1e3,
                        color="#35C2B3", alpha=alfa, lw=0, label=f"Banda {nivel} %")
    ax.plot(hist["mes"], hist["venta_usd"] / 1e3, color="#5B6B85", lw=2, label="Venta real")
    ax.plot(pron["mes"], pron["pronostico"] / 1e3, color="#0F7F74", lw=2.5, marker="o", ms=4,
            label="Pronóstico oficial (Chronos-2 + ingenuo)")
    ax.set_title("MedSur · Total regional: pronóstico a 12 meses", loc="left", fontsize=13)
    ax.set_ylabel("Miles de USD")
    ax.grid(axis="y", alpha=0.3)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    fig.tight_layout()
    FIG.parent.mkdir(exist_ok=True)
    fig.savefig(FIG, dpi=150)


# --- Esto corre al ejecutar "python src/pronosticar.py" -----------------------------------
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--meses", type=int, default=12, help="horizonte, de 3 a 12 meses (por defecto 12)")
    meses = ap.parse_args().meses
    if not 3 <= meses <= 12:
        raise SystemExit("El horizonte debe estar entre 3 y 12 meses.")
    try:
        tabla, ventas = pronosticar(meses)
    except ImportError:
        raise SystemExit("Falta instalar Chronos. Corre:\n"
                         "  pip install torch --index-url https://download.pytorch.org/whl/cpu\n"
                         "  pip install chronos-forecasting")
    tabla.to_csv(SALIDA, index=False)
    sen = senales(tabla)
    sen.to_csv(SAL_SEN, index=False)
    with pd.ExcelWriter(SAL_PBI, datetime_format="yyyy-mm-dd") as w:   # el que conecta Power BI (fechas como fecha)
        tabla.to_excel(w, sheet_name="Pronostico", index=False)
        sen.to_excel(w, sheet_name="Senales", index=False)
    graficar(tabla, ventas)

    # Resumen en pantalla: el total regional mes a mes, con su banda de 80 %
    tot = tabla[(tabla["serie"] == "Total regional") & (tabla["tipo"] == "Pronóstico")].set_index("mes")
    vista = (tot[["pronostico", "bajo_80", "alto_80"]] / 1e3).round(0).astype(int)
    meses_es = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    vista.index = [f"{meses_es[d.month - 1]} {d.year}" for d in vista.index]
    print("\nTotal regional, miles de USD (banda de 80 %: 8 de cada 10 veces la venta cae entre mínimo y máximo):\n")
    print(vista.rename(columns={"pronostico": "Pronóstico", "bajo_80": "Mínimo", "alto_80": "Máximo"}).to_string())
    h = sen["horizonte"].max()
    vista = sen[(sen["horizonte"] == h) & (sen["confianza"] == 80) & sen["nivel"].isin(["Región", "País", "Canal"])]
    vista = vista.assign(cumplimiento=(vista["cumplimiento"] * 100).round(0).astype(int).astype(str) + " %",
                         falta=(vista["falta_por_mes"] / 1e3).round(0).astype(int))
    print(f"\n¿Quién llega a la meta? Próximos {h} meses, confianza 80 % (falta por mes en miles de USD):\n")
    print(vista[["serie", "cumplimiento", "falta", "prob_texto", "senal"]]
          .rename(columns={"serie": "", "cumplimiento": "Cumplimiento", "falta": "Falta/mes",
                           "prob_texto": "Probabilidad", "senal": "Señal"}).to_string(index=False))
    print(f"\nTabla para Power BI: {SALIDA.relative_to(RAIZ)}")
    print(f"Señales para Power BI: {SAL_SEN.relative_to(RAIZ)}")
    print(f"Excel para conectar en Power BI: {SAL_PBI.relative_to(RAIZ)}")
    print(f"Gráfico: {FIG.relative_to(RAIZ)}")
