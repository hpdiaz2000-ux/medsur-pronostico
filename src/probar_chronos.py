"""Etapa 2 · Primera prueba de Chronos-2 (la IA) contra la vara mínima.

Esconde los últimos 6 meses cerrados, le pide a Chronos-2 que los pronostique sin
haberlos visto, y compara su error con el del "ingenuo estacional" (repetir el mismo
mes del año anterior). Corre en el PC: Chronos-2 se descarga una sola vez (≈ 500 MB).

Uso:
    python src/probar_chronos.py

Requisitos (una vez, ver README):
    pip install torch --index-url https://download.pytorch.org/whl/cpu
    pip install chronos-forecasting
"""
from pathlib import Path
import time
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "data" / "processed" / "ventas_mensuales.csv"
SALIDA = RAIZ / "data" / "processed" / "prueba_chronos.csv"
OCULTOS = 6


def mape(real: pd.Series, pron: pd.Series) -> float:
    return float(((real - pron).abs() / real).mean() * 100)


def main():
    from chronos import Chronos2Pipeline   # se importa aquí para que el mensaje de error sea claro

    df = pd.read_csv(DATOS, parse_dates=["mes"])
    meses = sorted(df["mes"].unique())
    corte = meses[-OCULTOS - 1]                     # último mes que el modelo puede ver
    visto = df[df["mes"] <= corte]
    oculto = df[df["mes"] > corte]
    print(f"El modelo ve hasta {pd.Timestamp(corte):%b %Y} y pronostica {OCULTOS} meses que no ha visto.")

    print("Cargando Chronos-2 (la primera vez se descarga; puede tardar unos minutos)…")
    t0 = time.time()
    modelo = Chronos2Pipeline.from_pretrained("amazon/chronos-2", device_map="cpu")
    pron = modelo.predict_df(
        visto.rename(columns={"serie": "item_id", "mes": "timestamp", "venta_usd": "target"}),
        prediction_length=OCULTOS,
        quantile_levels=[0.05, 0.1, 0.5, 0.9, 0.95],
    )
    print(f"Listo en {time.time() - t0:.0f} s.\n")

    pron = pron.rename(columns={"item_id": "serie", "timestamp": "mes", "0.5": "chronos"})
    comp = oculto.merge(pron[["serie", "mes", "chronos", "0.1", "0.9"]], on=["serie", "mes"])
    anio_antes = df.assign(mes=df["mes"] + pd.DateOffset(years=1)).rename(columns={"venta_usd": "ingenuo"})
    comp = comp.merge(anio_antes, on=["serie", "mes"])

    filas = []
    for serie, g in comp.groupby("serie"):
        filas.append({"Serie": serie,
                      "Chronos-2 (MAPE %)": round(mape(g["venta_usd"], g["chronos"]), 1),
                      "Ingenuo estacional (MAPE %)": round(mape(g["venta_usd"], g["ingenuo"]), 1),
                      "Real dentro de la banda 80 %": f"{((g['venta_usd'] >= g['0.1']) & (g['venta_usd'] <= g['0.9'])).sum()} de {len(g)}"})
    tabla = pd.DataFrame(filas).set_index("Serie")
    tabla["Gana"] = (tabla["Chronos-2 (MAPE %)"] < tabla["Ingenuo estacional (MAPE %)"]).map(
        {True: "Chronos-2", False: "Ingenuo"})
    print(tabla.to_string())
    comp.to_csv(SALIDA, index=False)
    print(f"\nDetalle mes a mes guardado en {SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    try:
        main()
    except ImportError:
        raise SystemExit("Falta instalar Chronos. Corre:\n"
                         "  pip install torch --index-url https://download.pytorch.org/whl/cpu\n"
                         "  pip install chronos-forecasting")
