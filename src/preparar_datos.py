"""Etapa 1 · Prepara la venta mensual de MedSur para pronosticar.

QUÉ HACE, EN PALABRAS SIMPLES
    1. Abre el Excel de MedSur (el "vigente" que arma el cargador; si no existe, el original).
    2. Se queda con los pedidos que ya se facturaron.
    3. Suma lo facturado por mes: el total de la región y cada una de las 5 categorías.
    4. Deja fuera el mes que todavía no termina (si no, parecería una caída falsa).
    5. Guarda el resultado en data/processed/ventas_mensuales.csv.
    6. Hace lo mismo por país, por canal y por cada país y canal (donde están las metas)
       y lo guarda en data/processed/ventas_pais_canal.csv.

CÓMO SE USA
    python src/preparar_datos.py

QUÉ ENTREGA
    Un archivo con tres columnas: mes · serie (Total regional, Curación, …) · venta_usd
"""
# --- Librerías que usa este archivo ---------------------------------------------------
from pathlib import Path   # para escribir rutas de carpetas que funcionen en Windows y Linux
import pandas as pd        # la "planilla Excel" de Python: tablas, filtros, sumas

# --- Dónde están los archivos -----------------------------------------------------------
# RAIZ es la carpeta principal del proyecto (medsur-pronostico). Todo se ubica desde ahí,
# así el script funciona en cualquier computador sin cambiar rutas a mano.
RAIZ = Path(__file__).resolve().parents[1]
VIGENTE = RAIZ / "data" / "vigente" / "MedSur_Regional.xlsx"           # lo arma el cargador
ORIGINAL = RAIZ / "data" / "raw" / "MedSur_Regional_2024_2026.xlsx"     # la base que nunca se toca
EXCEL = VIGENTE if VIGENTE.exists() else ORIGINAL                       # usa el vigente si existe
SALIDA = RAIZ / "data" / "processed" / "ventas_mensuales.csv"
SALIDA_PC = RAIZ / "data" / "processed" / "ventas_pais_canal.csv"


def ultimo_mes_cerrado(fecha_corte: pd.Timestamp) -> pd.Period:
    """Devuelve el último mes completo.

    Ejemplo: si los datos llegan al 10-nov-2026, noviembre está incompleto,
    así que el último mes cerrado es octubre. Si llegan al 30-nov, es noviembre.
    """
    mes = fecha_corte.to_period("M")
    return mes if fecha_corte == mes.end_time.normalize() else mes - 1


def preparar(excel: Path = EXCEL) -> pd.DataFrame:
    """Lee el Excel y devuelve la venta mensual por serie (ver los pasos arriba)."""

    # Paso 1 · Abrir las hojas que necesitamos del Excel
    pedidos = pd.read_excel(excel, "Pedidos")
    productos = pd.read_excel(excel, "Productos")[["SKU", "Categoría"]]

    # Paso 2 · Solo lo facturado, y a cada línea se le pega su categoría (como un BUSCARV por SKU)
    facturado = pedidos.dropna(subset=["Fecha factura"]).merge(productos, on="SKU")
    facturado["mes"] = pd.to_datetime(facturado["Fecha factura"]).dt.to_period("M")

    # Paso 3 · Leer la fecha de corte desde la hoja Info y sacar el mes incompleto
    info = pd.read_excel(excel, "Info").set_index("Campo")["Valor"]
    corte = pd.to_datetime(str(info["Fecha de corte"])[:10], dayfirst=True)
    cierre = ultimo_mes_cerrado(corte)
    facturado = facturado[facturado["mes"] <= cierre]

    # Paso 4 · Sumar por mes: una columna para el total y una por categoría (como una tabla dinámica)
    total = facturado.groupby("mes")["Monto facturado (USD)"].sum().rename("Total regional")
    por_cat = facturado.pivot_table(index="mes", columns="Categoría",
                                    values="Monto facturado (USD)", aggfunc="sum")
    ancho = pd.concat([total, por_cat], axis=1).fillna(0)

    # Paso 5 · Pasar de "una columna por serie" a "una fila por mes y serie"
    # (formato largo: es el que piden los modelos y el que lee Power BI más fácil)
    largo = (ancho.reset_index(names="mes")
                  .melt(id_vars="mes", var_name="serie", value_name="venta_usd"))
    largo["mes"] = largo["mes"].dt.to_timestamp()
    largo["venta_usd"] = largo["venta_usd"].round(2)
    return largo.sort_values(["serie", "mes"]).reset_index(drop=True)


def preparar_pais_canal(excel: Path = EXCEL) -> pd.DataFrame:
    """Venta mensual por país, por canal y por cada combinación país y canal.

    Son los mismos cortes en que están las metas, así el pronóstico se puede comparar con ellas.
    Nombres de las series: "Chile", "Directo", "Chile | Directo".
    """
    pedidos = pd.read_excel(excel, "Pedidos")
    facturado = pedidos.dropna(subset=["Fecha factura"]).copy()
    facturado["mes"] = pd.to_datetime(facturado["Fecha factura"]).dt.to_period("M")
    info = pd.read_excel(excel, "Info").set_index("Campo")["Valor"]
    corte = pd.to_datetime(str(info["Fecha de corte"])[:10], dayfirst=True)
    facturado = facturado[facturado["mes"] <= ultimo_mes_cerrado(corte)]
    facturado["País | Canal"] = facturado["País"] + " | " + facturado["Canal"]

    partes = []
    for columna in ["País", "Canal", "País | Canal"]:          # tres cortes, como tres tablas dinámicas
        t = facturado.pivot_table(index="mes", columns=columna,
                                  values="Monto facturado (USD)", aggfunc="sum").fillna(0)
        partes.append(t)
    ancho = pd.concat(partes, axis=1)
    largo = (ancho.reset_index(names="mes")
                  .melt(id_vars="mes", var_name="serie", value_name="venta_usd"))
    largo["mes"] = largo["mes"].dt.to_timestamp()
    largo["venta_usd"] = largo["venta_usd"].round(2)
    return largo.sort_values(["serie", "mes"]).reset_index(drop=True)


# --- Esto corre solo cuando ejecutas "python src/preparar_datos.py" ----------------------
# (si otro script importa este archivo, no se ejecuta: solo toma prestada la función preparar)
if __name__ == "__main__":
    df = preparar()
    SALIDA.parent.mkdir(parents=True, exist_ok=True)      # crea la carpeta si no existe
    df.to_csv(SALIDA, index=False)
    meses = df["mes"].nunique()
    print(f"{len(df)} filas · {df['serie'].nunique()} series · {meses} meses "
          f"({df['mes'].min():%b %Y} a {df['mes'].max():%b %Y}) → {SALIDA.relative_to(RAIZ)}")
    pc = preparar_pais_canal()
    pc.to_csv(SALIDA_PC, index=False)
    print(f"{len(pc)} filas · {pc['serie'].nunique()} series por país y canal → {SALIDA_PC.relative_to(RAIZ)}")
