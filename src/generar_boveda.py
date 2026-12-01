"""Etapa 1b · Genera la "bóveda": las ventas ficticias desde el 11-nov-2026 hasta dic-2027.

La bóveda se guarda aparte (data/boveda/) y nadie la lee directamente: el cargador
(src/cargador.py) la libera de a un mes, como si fuera el ERP cerrando el mes.

Cómo se inventa el futuro, sin copiar la receta de ningún modelo:
- Se toman las transacciones reales del mismo mes de 2025 (pedidos, cotizaciones,
  notas de crédito y gastos) y se corren 1 o 2 años hacia adelante.
- Cada categoría se escala por su propio ritmo: cuánto creció de 2025 a 2026 y un
  supuesto para 2027 (frenado, como muestra la etapa 1).
- Se agrega ruido mes a mes (±8 %) y dos sorpresas que ningún modelo puede ver venir:
    · Mayo 2027: licitación grande de Protección en Chile (+45 % ese mes en la categoría).
    · Desde septiembre 2027: un distribuidor mediano de Infusión (el 3.º en compras) deja de comprar.
- Metas 2027 = metas 2026 + 6 %.
Todo con semilla fija: la bóveda sale igual cada vez que se genera.
"""
from pathlib import Path
import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
EXCEL = RAIZ / "data" / "raw" / "MedSur_Regional_2024_2026.xlsx"
BOVEDA = RAIZ / "data" / "boveda" / "MedSur_boveda_2026-11_2027-12.xlsx"
CORTE_BASE = pd.Timestamp("2026-11-10")
SEMILLA = 2027

CRECIMIENTO_2027 = {"Curación": 0.06, "Diagnóstico": 0.04, "Infusión": 0.03,
                    "Inyección": -0.05, "Protección": 0.08}
RUIDO = 0.08
LICITACION = {"mes": "2027-05", "categoria": "Protección", "pais": "Chile", "alza": 0.45}
FUGA = {"desde": "2027-09", "categoria": "Infusión"}
ALZA_METAS = 0.06


def _ritmo_2026(pedidos, productos):
    """Crecimiento ene–oct 2026 contra ene–oct 2025, por categoría."""
    p = pedidos.dropna(subset=["Fecha factura"]).merge(productos, on="SKU")
    p["mes"] = p["Fecha factura"].dt.to_period("M")
    s25 = p[(p["mes"] >= "2025-01") & (p["mes"] <= "2025-10")].groupby("Categoría")["Monto facturado (USD)"].sum()
    s26 = p[(p["mes"] >= "2026-01") & (p["mes"] <= "2026-10")].groupby("Categoría")["Monto facturado (USD)"].sum()
    return (s26 / s25).to_dict()


def _meses_destino():
    return pd.period_range("2026-11", "2027-12", freq="M")


def generar():
    rng = np.random.default_rng(SEMILLA)
    hojas = pd.read_excel(EXCEL, sheet_name=None)
    ped, cot, nc, gas, met = (hojas[k].copy() for k in ["Pedidos", "Cotizaciones", "NotasCredito", "Gastos", "Metas"])
    prod = hojas["Productos"][["SKU", "Categoría"]]
    ritmo = _ritmo_2026(ped, prod)

    # Factor por mes destino y categoría: ritmo 2026 × (1 + supuesto 2027 si es 2027) × ruido
    factores = {}
    for m in _meses_destino():
        for cat in CRECIMIENTO_2027:
            f = ritmo[cat] * (1 + (CRECIMIENTO_2027[cat] if m.year == 2027 else 0))
            factores[(str(m), cat)] = f * float(np.exp(rng.normal(0, RUIDO)))
    factor_total = {m: np.mean([factores[(m, c)] for c in CRECIMIENTO_2027]) for m in {k[0] for k in factores}}

    # Pedidos: origen = mismo mes de 2025; se corre al mes destino
    ped = ped.merge(prod, on="SKU")
    ped["mes_origen"] = ped["Fecha pedido"].dt.to_period("M")
    fechas = ["Fecha pedido", "Fecha comprometida", "Fecha última entrega", "Fecha factura"]
    bloques, mapa_ids = [], {}
    for m in _meses_destino():
        origen = pd.Period(year=2025, month=m.month, freq="M")
        b = ped[ped["mes_origen"] == origen].copy()
        salto = pd.DateOffset(years=m.year - 2025)
        for c in fechas:
            b[c] = b[c] + salto
        if str(m) == "2026-11":                      # la base ya trae del 1 al 10 de noviembre
            b = b[b["Fecha pedido"] > CORTE_BASE]
        f = b["Categoría"].map(lambda cat: factores[(str(m), cat)])
        if str(m) == LICITACION["mes"]:
            f = f.where(~((b["Categoría"] == LICITACION["categoria"]) & (b["País"] == LICITACION["pais"])),
                        f * (1 + LICITACION["alza"]))
        for c in ["Cant. pedida", "Cant. entregada", "Cant. facturada"]:
            b[c] = (b[c] * f).round().astype(int)
        for c in ["Monto pedido (USD)", "Monto entregado (USD)", "Monto facturado (USD)", "Margen facturado (USD)"]:
            b[c] = (b[c] * f).round(2)
        bloques.append(b)
    nuevos = pd.concat(bloques, ignore_index=True)

    # Sorpresa 2: un distribuidor mediano de Infusión (3.º en compras) deja de comprar
    inf = nuevos[(nuevos["Categoría"] == FUGA["categoria"]) & (nuevos["Canal"] == "Distribuidor")]
    cliente_fuga = inf.groupby("ClienteID")["Monto pedido (USD)"].sum().sort_values().index[-3]
    nuevos = nuevos[~((nuevos["ClienteID"] == cliente_fuga) &
                      (nuevos["Fecha pedido"].dt.to_period("M") >= pd.Period(FUGA["desde"], "M")))]

    # IDs nuevos y consistentes entre tablas
    for i, viejo in enumerate(dict.fromkeys(zip(nuevos["PedidoID"], nuevos["Fecha pedido"].dt.year)), start=1):
        mapa_ids[viejo] = f"NP-F{i:06d}"
    nuevos["PedidoID"] = [mapa_ids[k] for k in zip(nuevos["PedidoID"], nuevos["Fecha pedido"].dt.year)]
    nuevos = nuevos.drop(columns=["Categoría", "mes_origen"])

    # Cotizaciones, notas de crédito y gastos: mismo corrimiento y factor total del mes
    def correr(df, col_fecha, cols_monto, por_cat=None):
        out = []
        for m in _meses_destino():
            b = df[df[col_fecha].dt.to_period("M") == pd.Period(year=2025, month=m.month, freq="M")].copy()
            salto = pd.DateOffset(years=m.year - 2025)
            for c in [c for c in df.columns if str(df[c].dtype).startswith("datetime")]:
                b[c] = b[c] + salto
            if str(m) == "2026-11":
                b = b[b[col_fecha] > CORTE_BASE]
            f = (b["SKU"].map(dict(zip(prod["SKU"], prod["Categoría"]))).map(lambda c: factores[(str(m), c)])
                 if por_cat else factor_total[str(m)])
            for c in cols_monto:
                b[c] = (b[c] * f).round(2)
            out.append(b)
        return pd.concat(out, ignore_index=True)

    cot_n = correr(cot, "Fecha cotización", ["Monto cotizado (USD)"])
    cot_n["CotizaciónID"] = [f"COT-F{i:06d}" for i in range(1, len(cot_n) + 1)]
    cot_n["PedidoID"] = [mapa_ids.get((p, y)) for p, y in zip(cot_n["PedidoID"], cot_n["Fecha cotización"].dt.year)]
    cot_n.loc[cot_n["Estado"] == "Aprobada", "Estado"] = np.where(
        cot_n.loc[cot_n["Estado"] == "Aprobada", "PedidoID"].isna(), "Rechazada", "Aprobada")

    nc_n = correr(nc, "Fecha NC", ["Monto NC (USD)"], por_cat=True)
    nc_n["PedidoID"] = [mapa_ids.get((p, y)) for p, y in zip(nc_n["PedidoID"], nc_n["Fecha NC"].dt.year)]
    nc_n = nc_n.dropna(subset=["PedidoID"])
    nc_n["NotaCréditoID"] = [f"NC-F{i:05d}" for i in range(1, len(nc_n) + 1)]

    gas_n = correr(gas, "Mes", ["Monto (USD)"])
    gas_n = gas_n[gas_n["Mes"] > CORTE_BASE]         # noviembre 2026 ya está en la base

    met_n = met[met["Año"] == 2026].copy()
    met_n["Mes"] = met_n["Mes"] + pd.DateOffset(years=1)
    met_n["Año"] = 2027
    met_n["Meta venta (USD)"] = (met_n["Meta venta (USD)"] * (1 + ALZA_METAS) / 100).round() * 100

    BOVEDA.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(BOVEDA) as w:
        for nombre, d in [("Pedidos", nuevos), ("Cotizaciones", cot_n), ("NotasCredito", nc_n),
                          ("Gastos", gas_n), ("Metas", met_n)]:
            d.to_excel(w, sheet_name=nombre, index=False)
        pd.DataFrame({"Supuesto": ["Semilla", "Ruido mensual", "Crecimiento 2027 por categoría",
                                   "Licitación", "Cliente que se va", "Alza de metas 2027"],
                      "Valor": [SEMILLA, f"±{RUIDO:.0%}", str(CRECIMIENTO_2027), str(LICITACION),
                                f"{cliente_fuga} desde {FUGA['desde']}", f"+{ALZA_METAS:.0%}"]}
                     ).to_excel(w, sheet_name="Supuestos", index=False)
    return nuevos, cliente_fuga


if __name__ == "__main__":
    nuevos, fuga = generar()
    print(f"Bóveda: {len(nuevos)} líneas de pedido, {nuevos['Fecha pedido'].min():%d-%b-%Y} a "
          f"{nuevos['Fecha pedido'].max():%d-%b-%Y}. Cliente que se va: {fuga} → {BOVEDA.relative_to(RAIZ)}")
