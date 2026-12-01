"""Cargador mensual · libera la bóveda hasta un mes, como si el ERP cerrara ese mes.

QUÉ HACE, EN PALABRAS SIMPLES
    Junta dos cosas en un solo Excel "vigente":
      · la base real de MedSur (enero 2024 al 10-nov-2026), que nunca se modifica, y
      · los meses de la bóveda (el futuro inventado) que ya "llegaron" según la fecha elegida.
    Lo que se pidió antes del corte pero se factura después queda abierto, como en la vida real.

Uso:
    python src/cargador.py                # hasta el último mes cerrado según la fecha de hoy
    python src/cargador.py --hasta 2027-06  # "máquina del tiempo" para demos y videos

Arma data/vigente/MedSur_Regional.xlsx = base real + lo que la bóveda tenga hasta el
último día de ese mes. Es la única fuente que leen el tablero y los modelos: nunca ven
lo que viene después. Con un cliente real, esta pieza se cambia por su ERP o su Excel.
"""
import argparse              # para leer opciones de la línea de comandos, como --hasta 2027-06
from pathlib import Path     # rutas de carpetas que funcionan en cualquier computador
import numpy as np           # cálculos con números
import pandas as pd          # tablas tipo Excel

# --- Archivos que usa ---------------------------------------------------------------------
RAIZ = Path(__file__).resolve().parents[1]                     # carpeta principal del proyecto
BASE = RAIZ / "data" / "raw" / "MedSur_Regional_2024_2026.xlsx"
BOVEDA = RAIZ / "data" / "boveda" / "MedSur_boveda_2026-11_2027-12.xlsx"
VIGENTE = RAIZ / "data" / "vigente" / "MedSur_Regional.xlsx"
CORTE_BASE = pd.Timestamp("2026-11-10")
MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


def _abrir_lo_no_facturado(p: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    """Lo pedido antes del corte pero facturado después aparece abierto, como en la vida real."""
    p = p.copy()
    fut_fact = p["Fecha factura"] > corte
    fut_entr = p["Fecha última entrega"] > corte
    p.loc[fut_entr, ["Cant. entregada", "Monto entregado (USD)", "N° entregas"]] = 0
    p.loc[fut_entr, ["Fecha última entrega", "Días pedido a entrega", "A tiempo", "Completo en 1a entrega"]] = np.nan
    p.loc[fut_fact, ["Cant. facturada", "Monto facturado (USD)", "Margen facturado (USD)"]] = 0
    p.loc[fut_fact, ["Fecha factura", "Días entrega a factura"]] = np.nan
    p.loc[fut_fact, "Estado"] = np.where(fut_entr[fut_fact], "En picking", "Entregado sin facturar")
    return p


def _cerrar_abiertos_de_la_base(p: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    """Los pedidos que la base dejó abiertos al 10-nov-2026 se van facturando entre 1 y 7 semanas después."""
    p = p.copy()
    abiertos = p["Fecha factura"].isna()
    dias = np.random.default_rng(2027).integers(7, 50, len(p))      # semilla fija: siempre igual
    fecha = np.maximum(p["Fecha pedido"] + pd.Timedelta(days=10), CORTE_BASE + pd.to_timedelta(dias, unit="D"))
    cerrar = abiertos & (fecha <= corte)
    margen_medio = (p.loc[~abiertos, "Margen facturado (USD)"].sum() / p.loc[~abiertos, "Monto facturado (USD)"].sum())
    p.loc[cerrar, "Cant. entregada"] = p.loc[cerrar, "Cant. pedida"]
    p.loc[cerrar, "Cant. facturada"] = p.loc[cerrar, "Cant. pedida"]
    p.loc[cerrar, "Monto entregado (USD)"] = p.loc[cerrar, "Monto pedido (USD)"]
    p.loc[cerrar, "Monto facturado (USD)"] = p.loc[cerrar, "Monto pedido (USD)"]
    p.loc[cerrar, "Margen facturado (USD)"] = (p.loc[cerrar, "Monto pedido (USD)"] * margen_medio).round(2)
    p.loc[cerrar, "Fecha última entrega"] = fecha[cerrar]
    p.loc[cerrar, "Fecha factura"] = fecha[cerrar]
    p.loc[cerrar, "Días pedido a entrega"] = (fecha[cerrar] - p.loc[cerrar, "Fecha pedido"]).dt.days
    p.loc[cerrar, "Días entrega a factura"] = 0
    p.loc[cerrar, "Estado"] = "Facturado"
    return p


def _calendario(hasta_anio: int) -> pd.DataFrame:
    f = pd.date_range("2024-01-01", f"{hasta_anio}-12-31", freq="D")
    return pd.DataFrame({"Fecha": f, "Año": f.year, "Mes N°": f.month, "Mes": [MESES[m - 1] for m in f.month],
                         "Año-Mes": f.strftime("%Y-%m"), "Trimestre": "T" + f.quarter.astype(str)})


def cargar(hasta: str | None = None) -> pd.Timestamp:
    if hasta is None:
        mes = pd.Timestamp.today().to_period("M") - 1
    else:
        mes = pd.Period(hasta, "M")
    corte = mes.end_time.normalize()
    if corte <= CORTE_BASE:
        raise SystemExit("La base ya llega al 10-nov-2026: elige un mes desde 2026-11.")

    # 1 · Abrir la base real y la bóveda (sheet_name=None = traer todas las hojas)
    base = pd.read_excel(BASE, sheet_name=None)
    bov = pd.read_excel(BOVEDA, sheet_name=None)
    hasta_bov = pd.read_excel(BOVEDA, "Pedidos")["Fecha pedido"].max()
    if corte > hasta_bov:
        raise SystemExit(f"La bóveda llega hasta {hasta_bov:%b %Y}. Genera más meses antes de cargar {mes}.")

    # 2 · Pedidos: base + bóveda hasta el corte; lo no facturado al corte queda abierto
    ped = pd.concat([_cerrar_abiertos_de_la_base(base["Pedidos"], corte),
                     bov["Pedidos"][bov["Pedidos"]["Fecha pedido"] <= corte]], ignore_index=True)
    ped = _abrir_lo_no_facturado(ped, corte)

    # 3 · Cotizaciones: las que aún no tienen respuesta al corte quedan "Pendiente"
    cot = pd.concat([base["Cotizaciones"], bov["Cotizaciones"][bov["Cotizaciones"]["Fecha cotización"] <= corte]],
                    ignore_index=True)
    pend = cot["Fecha respuesta"] > corte
    cot.loc[pend, ["Fecha respuesta", "Días a respuesta", "PedidoID"]] = np.nan
    cot.loc[pend, "Estado"] = "Pendiente"

    # 4 · Notas de crédito, gastos y metas hasta el corte
    nc = pd.concat([base["NotasCredito"], bov["NotasCredito"][bov["NotasCredito"]["Fecha NC"] <= corte]],
                   ignore_index=True)
    nc = nc[nc["PedidoID"].isin(ped.loc[ped["Fecha factura"].notna(), "PedidoID"])]
    gas = pd.concat([base["Gastos"], bov["Gastos"][bov["Gastos"]["Mes"] <= corte]], ignore_index=True)
    met = pd.concat([base["Metas"], bov["Metas"]], ignore_index=True)   # las metas se conocen desde enero

    # 5 · Anotar la nueva fecha de corte en la hoja Info (la lee preparar_datos.py)
    info = base["Info"].copy()
    info.loc[info["Campo"] == "Período", "Valor"] = f"Enero 2024 a {corte:%d-%m-%Y}"
    info.loc[info["Campo"] == "Fecha de corte", "Valor"] = (
        f"{corte:%d-%m-%Y}: datos ficticios liberados por el cargador mensual (desde nov-2026 vienen de la bóveda)")

    # 6 · Guardar todo en el Excel vigente, con las mismas hojas que lee el tablero
    hojas = dict(base)
    hojas.update({"Info": info, "Pedidos": ped, "Cotizaciones": cot, "NotasCredito": nc,
                  "Gastos": gas, "Metas": met, "Calendario": _calendario(max(corte.year, 2026))})
    VIGENTE.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(VIGENTE) as w:
        for nombre, d in hojas.items():
            d.to_excel(w, sheet_name=nombre, index=False)
    return corte


# --- Esto corre al ejecutar "python src/cargador.py" ---------------------------------------
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hasta", help="último mes a liberar, formato AAAA-MM (por defecto: el mes pasado)")
    corte = cargar(ap.parse_args().hasta)
    print(f"Base vigente al {corte:%d-%m-%Y} → {VIGENTE.relative_to(RAIZ)}")
