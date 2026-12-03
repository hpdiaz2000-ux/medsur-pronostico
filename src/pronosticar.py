"""Etapa 3 · El pronóstico oficial: 12 meses hacia adelante con la pareja IA + clásico.

QUÉ HACE, EN PALABRAS SIMPLES
    1. Lee la venta mensual (la que arma preparar_datos.py).
    2. Le pide a Chronos-2 (la IA) los próximos 12 meses, con su rango de incertidumbre.
    3. Calcula el ingenuo estacional: repetir lo que se vendió el mismo mes del año anterior.
    4. El pronóstico oficial es el PROMEDIO de los dos. En la competencia (etapa 2) esta
       pareja se equivocó 17 % en promedio, contra 20 % del mejor modelo solo.
    5. Agrega bandas de confianza de 80 %, 90 % y 95 %: el rango donde debería caer la venta.
    6. Guarda una tabla para Power BI y un gráfico del total regional.

CÓMO SE USA
    python src/pronosticar.py              # 12 meses desde el último mes cerrado
    python src/pronosticar.py --meses 6    # otro horizonte (de 3 a 12)

CÓMO SE ARMAN LAS BANDAS
    Chronos-2 entrega cuantiles: "hay 10 % de probabilidad de vender menos que esto",
    "90 % de vender menos que esto", etc. Se mide cuánto se aleja cada cuantil de su
    pronóstico central (en %) y esa misma distancia se aplica alrededor del pronóstico
    oficial. En la competencia, la banda de 80 % contuvo la venta real el 90 % de las
    veces: es prudente, prefiere ser un poco ancha antes que quedarse corta.

QUÉ ENTREGA
    data/processed/pronostico_oficial.csv   una fila por serie y mes (formato largo, para Power BI)
    figuras/pronostico_total.png            historia + pronóstico + bandas del total regional
"""
import argparse
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "data" / "processed" / "ventas_mensuales.csv"
SALIDA = RAIZ / "data" / "processed" / "pronostico_oficial.csv"
FIG = RAIZ / "figuras" / "pronostico_total.png"

# Cuantiles que se le piden a Chronos-2: 0.5 es el centro; los otros arman las bandas
#   80 % de confianza = entre 0.10 y 0.90 · 90 % = entre 0.05 y 0.95 · 95 % = entre 0.025 y 0.975
CUANTILES = [0.025, 0.05, 0.1, 0.5, 0.9, 0.95, 0.975]
BANDAS = {80: (0.1, 0.9), 90: (0.05, 0.95), 95: (0.025, 0.975)}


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


def pronosticar(meses: int = 12) -> pd.DataFrame:
    # Paso 1 · La historia de ventas
    ventas = pd.read_csv(DATOS, parse_dates=["mes"])
    corte = ventas["mes"].max()
    print(f"Historia: {ventas['mes'].min():%b %Y} a {corte:%b %Y}. Pronóstico: {meses} meses.")

    # Pasos 2 y 3 · Los dos integrantes del equipo
    ia = chronos_cuantiles(ventas, meses)
    ia["mes"] = pd.to_datetime(ia["mes"])
    tabla = ia.merge(ingenuo_estacional(ventas, meses), on=["serie", "mes"])

    # Paso 4 · El pronóstico oficial = promedio de la IA (su centro, 0.5) y el ingenuo
    tabla["chronos"] = tabla["0.5"]
    tabla["pronostico"] = (tabla["chronos"] + tabla["ingenuo"]) / 2

    # Paso 5 · Bandas: la distancia en % de cada cuantil de Chronos, aplicada al pronóstico oficial
    for nivel, (q_bajo, q_alto) in BANDAS.items():
        tabla[f"bajo_{nivel}"] = tabla["pronostico"] * tabla[str(q_bajo)] / tabla["0.5"]
        tabla[f"alto_{nivel}"] = tabla["pronostico"] * tabla[str(q_alto)] / tabla["0.5"]

    # Paso 6 · Ordenar y dejar solo lo que necesita Power BI
    tabla["meses_adelante"] = ((tabla["mes"].dt.year - corte.year) * 12
                               + tabla["mes"].dt.month - corte.month)
    tabla["ultimo_mes_real"] = corte
    columnas = ["serie", "mes", "meses_adelante", "pronostico", "bajo_80", "alto_80", "bajo_90",
                "alto_90", "bajo_95", "alto_95", "chronos", "ingenuo", "ultimo_mes_real"]
    tabla = tabla[columnas].sort_values(["serie", "mes"]).reset_index(drop=True)
    tabla[columnas[3:12]] = tabla[columnas[3:12]].round(2)
    return tabla, ventas


def graficar(tabla: pd.DataFrame, ventas: pd.DataFrame) -> None:
    """Historia del total regional, el pronóstico oficial y sus tres bandas."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    hist = ventas[ventas["serie"] == "Total regional"]
    pron = tabla[tabla["serie"] == "Total regional"]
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
    graficar(tabla, ventas)

    # Resumen en pantalla: el total regional mes a mes, con su banda de 80 %
    tot = tabla[tabla["serie"] == "Total regional"].set_index("mes")
    vista = (tot[["pronostico", "bajo_80", "alto_80"]] / 1e3).round(0).astype(int)
    meses_es = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    vista.index = [f"{meses_es[d.month - 1]} {d.year}" for d in vista.index]
    print("\nTotal regional, miles de USD (banda de 80 %: 8 de cada 10 veces la venta cae entre mínimo y máximo):\n")
    print(vista.rename(columns={"pronostico": "Pronóstico", "bajo_80": "Mínimo", "alto_80": "Máximo"}).to_string())
    suma = tabla.groupby("serie")["pronostico"].sum() / 1e6
    print("\nVenta pronosticada para todo el horizonte (millones de USD):\n")
    print(suma.round(2).to_string())
    print(f"\nTabla para Power BI: {SALIDA.relative_to(RAIZ)}")
    print(f"Gráfico: {FIG.relative_to(RAIZ)}")
