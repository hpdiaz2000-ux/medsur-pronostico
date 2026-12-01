"""Etapa 1 · Prepara la venta mensual de MedSur para pronosticar.

Lee el Excel vigente de MedSur (el que arma el cargador; si no existe, la base original), suma lo facturado por mes (según la fecha de factura)
para el total regional y para cada categoría, y deja fuera el mes incompleto.
Resultado: data/processed/ventas_mensuales.csv con columnas mes, serie, venta_usd.
"""
from pathlib import Path
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
VIGENTE = RAIZ / "data" / "vigente" / "MedSur_Regional.xlsx"
EXCEL = VIGENTE if VIGENTE.exists() else RAIZ / "data" / "raw" / "MedSur_Regional_2024_2026.xlsx"
SALIDA = RAIZ / "data" / "processed" / "ventas_mensuales.csv"


def ultimo_mes_cerrado(fecha_corte: pd.Timestamp) -> pd.Period:
    """Si la fecha de corte no es el último día del mes, ese mes está incompleto."""
    mes = fecha_corte.to_period("M")
    return mes if fecha_corte == mes.end_time.normalize() else mes - 1


def preparar(excel: Path = EXCEL) -> pd.DataFrame:
    pedidos = pd.read_excel(excel, "Pedidos")
    productos = pd.read_excel(excel, "Productos")[["SKU", "Categoría"]]

    facturado = pedidos.dropna(subset=["Fecha factura"]).merge(productos, on="SKU")
    facturado["mes"] = pd.to_datetime(facturado["Fecha factura"]).dt.to_period("M")

    info = pd.read_excel(excel, "Info").set_index("Campo")["Valor"]
    corte = pd.to_datetime(str(info["Fecha de corte"])[:10], dayfirst=True)
    cierre = ultimo_mes_cerrado(corte)
    facturado = facturado[facturado["mes"] <= cierre]

    total = facturado.groupby("mes")["Monto facturado (USD)"].sum().rename("Total regional")
    por_cat = facturado.pivot_table(index="mes", columns="Categoría",
                                    values="Monto facturado (USD)", aggfunc="sum")
    ancho = pd.concat([total, por_cat], axis=1).fillna(0)

    largo = (ancho.reset_index(names="mes")
                  .melt(id_vars="mes", var_name="serie", value_name="venta_usd"))
    largo["mes"] = largo["mes"].dt.to_timestamp()
    largo["venta_usd"] = largo["venta_usd"].round(2)
    return largo.sort_values(["serie", "mes"]).reset_index(drop=True)


if __name__ == "__main__":
    df = preparar()
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(SALIDA, index=False)
    meses = df["mes"].nunique()
    print(f"{len(df)} filas · {df['serie'].nunique()} series · {meses} meses "
          f"({df['mes'].min():%b %Y} a {df['mes'].max():%b %Y}) → {SALIDA.relative_to(RAIZ)}")
