"""Etapa 2 · La competencia: clásicos contra IA con backtesting walk-forward.

QUÉ HACE, EN PALABRAS SIMPLES
    Es como un examen para los modelos. Se "devuelve el tiempo" a un mes del pasado, se le
    muestran al modelo solo los datos hasta ese mes, y se le pide adivinar los 6 siguientes.
    Como esos meses ya ocurrieron, se puede medir cuánto se equivocó. Se repite moviendo el
    mes de corte hacia adelante (por eso "walk-forward": caminar hacia adelante), y al final
    gana el modelo que, en promedio, se equivocó menos.

En varios puntos del pasado ("orígenes"), cada modelo aprende SOLO con lo que había
hasta ese mes y pronostica los meses siguientes que no ha visto. Después se compara
con lo que realmente pasó. Así nadie hace trampa viendo el futuro.

Competidores:
    Ingenuo estacional  repetir el mismo mes del año anterior (la vara mínima)
    Holt-Winters        nivel + tendencia amortiguada + estacionalidad
    SARIMA              (1,0,0)(0,1,1)12 con constante
    LightGBM            machine learning con rezagos 1, 2, 3 y 12 y el mes del año
    Chronos-2           modelo fundacional de Amazon, sin entrenar con nuestros datos

Uso:
    python src/competencia.py                 # usa la base vigente
    python src/competencia.py --sin-chronos   # solo los clásicos (rápido, sin la IA)

Resultados:
    data/processed/competencia_pronosticos.csv   cada pronóstico, origen y modelo
    data/processed/competencia_resumen.csv       error (MAPE) por serie, modelo y distancia
    figuras/competencia_total.gif / .mp4         la animación del total regional
"""
import argparse
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "data" / "processed" / "ventas_mensuales.csv"
SAL_PRON = RAIZ / "data" / "processed" / "competencia_pronosticos.csv"
SAL_RES = RAIZ / "data" / "processed" / "competencia_resumen.csv"
FIG = RAIZ / "figuras"

H = 6                 # meses que se pronostican en cada origen
MIN_ENTRENA = 24      # mínimo 2 años para aprender la estacionalidad
COLORES = {"Ingenuo estacional": "#9C8AE0", "Holt-Winters": "#1E9E6B", "SARIMA": "#2F7FBF",
           "LightGBM": "#D9822B", "Chronos-2": "#35C2B3"}


# =========================================================================================
# LOS MODELOS. Cada uno recibe la historia de ventas (y) y devuelve los próximos H meses.
# =========================================================================================
def ingenuo(y):
    """Repite lo que se vendió el mismo mes del año anterior. Si un modelo no le gana a esto, no aporta."""
    idx = pd.date_range(y.index[-1] + pd.offsets.MonthBegin(1), periods=H, freq="MS")
    return pd.Series([y[d - pd.DateOffset(years=1)] for d in idx], idx)


def holt_winters(y):
    """Separa la venta en nivel, tendencia y patrón de cada mes; la tendencia se 'amortigua' para no exagerar."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    m = ExponentialSmoothing(y, trend="add", damped_trend=True, seasonal="add", seasonal_periods=12).fit()
    return m.forecast(H)


def sarima(y):
    """Explica cada mes con el mes anterior y con el mismo mes del año pasado (modelo estadístico clásico)."""
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    with warnings.catch_warnings():                      # con pocos datos statsmodels avisa mucho
        warnings.simplefilter("ignore")
        m = SARIMAX(y, order=(1, 0, 0), seasonal_order=(0, 1, 1, 12), trend="c").fit(disp=False)
        return m.forecast(H)


def lightgbm(y):
    """Machine learning: aprende la relación entre la venta y la de 1, 2, 3 y 12 meses antes.

    Para pronosticar 6 meses lo hace de a uno: predice el mes 1, lo usa para predecir el 2, y así.
    """
    from lightgbm import LGBMRegressor
    rezagos = [1, 2, 3, 12]
    def fila(serie, fecha):
        return [serie[fecha - pd.DateOffset(months=r)] for r in rezagos] + [fecha.month]
    hist = y.copy()
    X = [fila(hist, d) for d in hist.index[12:]]
    m = LGBMRegressor(n_estimators=200, learning_rate=0.05, min_child_samples=3, num_leaves=7, verbose=-1)
    m.fit(np.array(X), hist.values[12:])
    for _ in range(H):                                   # pronóstico recursivo, mes a mes
        d = hist.index[-1] + pd.offsets.MonthBegin(1)
        hist.loc[d] = float(m.predict(np.array([fila(hist, d)]))[0])
    return hist.iloc[-H:]


CLASICOS = {"Ingenuo estacional": ingenuo, "Holt-Winters": holt_winters, "SARIMA": sarima, "LightGBM": lightgbm}


def chronos(ventanas):
    # La IA: no se entrena con nuestros datos. Lee cada historia y propone cómo sigue.
    """Pronostica todas las ventanas de una vez. ventanas: {(serie, origen): historia}."""
    from chronos import Chronos2Pipeline
    filas = [pd.DataFrame({"item_id": f"{s}|{o:%Y-%m}", "timestamp": y.index, "target": y.values})
             for (s, o), y in ventanas.items()]
    modelo = Chronos2Pipeline.from_pretrained("amazon/chronos-2", device_map="cpu")
    p = modelo.predict_df(pd.concat(filas), prediction_length=H, quantile_levels=[0.1, 0.5, 0.9])
    p[["serie", "origen"]] = p["item_id"].str.split("|", expand=True)
    p["origen"] = pd.to_datetime(p["origen"])
    return p.rename(columns={"timestamp": "mes", "0.5": "pron", "0.1": "p10", "0.9": "p90"})


# =========================================================================================
# LA COMPETENCIA
# =========================================================================================
def competir(usar_chronos=True):
    # 1 · Leer la venta mensual y armar una tabla con una columna por serie
    df = pd.read_csv(DATOS, parse_dates=["mes"])
    ancho = df.pivot(index="mes", columns="serie", values="venta_usd").asfreq("MS")
    # 2 · Elegir los meses de corte: desde que hay 2 años de historia hasta el penúltimo mes
    origenes = ancho.index[MIN_ENTRENA - 1: len(ancho) - 1]          # último mes visto en cada ventana
    print(f"{len(ancho)} meses · {len(origenes)} orígenes ({origenes[0]:%b %Y} a {origenes[-1]:%b %Y}) · "
          f"{ancho.shape[1]} series · hasta {H} meses adelante")

    # 3 · Para cada serie y cada mes de corte, cada modelo clásico pronostica 6 meses
    filas, ventanas = [], {}
    for s in ancho:
        for o in origenes:
            y = ancho[s][:o]
            ventanas[(s, o)] = y
            for nombre, f in CLASICOS.items():
                try:
                    p = f(y)
                except Exception:
                    continue
                for h, (d, v) in enumerate(p.items(), start=1):
                    filas.append({"serie": s, "origen": o, "mes": d, "h": h, "modelo": nombre, "pron": v})
    pron = pd.DataFrame(filas)

    # 4 · Chronos-2 pronostica todas las ventanas juntas (es más rápido así)
    if usar_chronos:
        try:
            t0 = time.time()
            c = chronos(ventanas)
            c["h"] = c.groupby(["serie", "origen"]).cumcount() + 1
            c["modelo"] = "Chronos-2"
            pron = pd.concat([pron, c[["serie", "origen", "mes", "h", "modelo", "pron", "p10", "p90"]]])
            print(f"Chronos-2 listo en {time.time() - t0:.0f} s")
        except ImportError:
            print("Chronos-2 no está instalado: compiten solo los clásicos (ver README).")

    # 5 · Comparar cada pronóstico con lo que realmente pasó y calcular el error %
    #     (MAPE = cuánto se equivocó, en % de la venta real; menor es mejor)
    real = df.rename(columns={"venta_usd": "real"})
    pron = pron.merge(real, on=["serie", "mes"], how="inner")      # solo meses que ya ocurrieron
    pron["ape"] = (pron["pron"] - pron["real"]).abs() / pron["real"] * 100
    pron.to_csv(SAL_PRON, index=False)

    # 6 · Resumir: error promedio por serie y modelo, y por distancia (1 a 6 meses adelante)
    res = (pron.groupby(["serie", "modelo", "h"])["ape"].mean().rename("mape").reset_index())
    res.to_csv(SAL_RES, index=False)
    tabla = pron.groupby(["serie", "modelo"])["ape"].mean().unstack().round(1)
    tabla = tabla[[m for m in COLORES if m in tabla.columns]]
    tabla["Gana"] = tabla.idxmin(axis=1)
    print("\nError promedio (MAPE %) de todas las ventanas:\n")
    print(tabla.to_string())
    print("\nError por distancia, total regional:\n")
    print(res[res["serie"] == "Total regional"].pivot(index="h", columns="modelo", values="mape").round(1).to_string())
    return ancho, pron


# =========================================================================================
# LA ANIMACIÓN: un cuadro por cada mes de corte, con los 5 pronósticos y el marcador
# =========================================================================================
def animar(ancho, pron, serie="Total regional"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.animation import FuncAnimation, PillowWriter

    y = ancho[serie] / 1e3
    p = pron[pron["serie"] == serie].copy()
    p["pron"] /= 1e3
    origenes = sorted(p["origen"].unique())
    modelos = [m for m in COLORES if m in p["modelo"].unique()]
    BG, CARD, FG, MUT, GRID = "#0B1220", "#121A2A", "#E8EEF7", "#8C9CB4", "#24324A"
    plt.rcParams.update({"text.color": FG, "axes.labelcolor": MUT, "xtick.color": MUT, "ytick.color": MUT})
    fig = plt.figure(figsize=(12.8, 7.2), dpi=100, facecolor=BG)
    ax = fig.add_axes([0.06, 0.13, 0.6, 0.66], facecolor=CARD)
    bx = fig.add_axes([0.8, 0.22, 0.17, 0.5], facecolor=BG)

    def cuadro(i):
        o = pd.Timestamp(origenes[i])
        ax.clear(); bx.clear(); fig.texts.clear()
        ax.set_facecolor(CARD); ax.grid(color=GRID); ax.set_axisbelow(True)
        for sp in ax.spines.values(): sp.set_visible(False)
        visto, fut = y[:o], y[o + pd.offsets.MonthBegin(1): o + pd.offsets.MonthBegin(H)]
        ax.axvspan(o + pd.Timedelta(days=15), y.index[-1] + pd.Timedelta(days=40), color="#18233A", zorder=0)
        ax.plot(visto.index, visto.values, color=FG, lw=2, label="Lo que el modelo ya vio")
        ax.plot(fut.index, fut.values, "o", color="#F5A55E", ms=7, label="Lo que realmente pasó")
        for m in modelos:
            q = p[(p["origen"] == o) & (p["modelo"] == m)]
            ax.plot(q["mes"], q["pron"], "--", color=COLORES[m], lw=2, label=m)
        ax.set_xlim(y.index[0], y.index[-1] + pd.Timedelta(days=40))
        ax.set_ylim(y.min() * 0.7, y.max() * 1.2); ax.set_ylabel(f"{serie} (US$ mil)")
        ax.legend(loc="upper left", fontsize=8.5, frameon=False, ncol=3)
        acum = p[p["origen"] <= o].groupby("modelo")["ape"].mean().sort_values()
        b = bx.barh(range(len(acum)), acum.values, color=[COLORES[m] for m in acum.index], height=0.6)
        bx.set_yticks(range(len(acum)), acum.index, fontsize=10, color=FG); bx.invert_yaxis()
        bx.set_xlim(0, acum.max() * 1.35); bx.set_xticks([])
        for sp in bx.spines.values(): sp.set_visible(False)
        for r, v in zip(b, acum.values):
            bx.text(v + acum.max() * 0.03, r.get_y() + r.get_height() / 2, f"{v:.1f} %", va="center", color=FG)
        bx.set_title("Error promedio acumulado", loc="left", fontsize=11, color=FG)
        fig.text(0.06, 0.91, "Clásicos contra IA · backtesting walk-forward", fontsize=20, fontweight="bold")
        fig.text(0.06, 0.865, f"Cada modelo aprende hasta {o:%b %Y} y pronostica {H} meses que no ha visto. "
                 "Datos ficticios de MedSur.", fontsize=10.5, color=MUT)

    anim = FuncAnimation(fig, cuadro, frames=len(origenes), interval=1100)
    nombre = serie.lower().replace(" regional", "").replace(" ", "_")
    anim.save(FIG / f"competencia_{nombre}.gif", writer=PillowWriter(fps=1), savefig_kwargs={"facecolor": BG})
    try:
        from matplotlib.animation import FFMpegWriter
        anim.save(FIG / f"competencia_{nombre}.mp4", writer=FFMpegWriter(fps=1, bitrate=2500),
                  savefig_kwargs={"facecolor": BG})
    except Exception:
        pass                                            # sin ffmpeg queda solo el GIF
    plt.close(fig)
    print(f"\nAnimación guardada en figuras/competencia_{nombre}.gif")


# --- Esto corre al ejecutar "python src/competencia.py" -------------------------------------
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Competencia de modelos con backtesting walk-forward")
    ap.add_argument("--sin-chronos", action="store_true", help="omitir Chronos-2 (más rápido)")
    a = ap.parse_args()
    ancho, pron = competir(usar_chronos=not a.sin_chronos)
    animar(ancho, pron)
