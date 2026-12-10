# MedSur Pronóstico · Clásicos contra IA

**¿Cuánto vamos a vender en los próximos meses, y por qué deberíamos confiar en ese número?**

Segunda parte del [tablero MedSur de ventas regionales](https://github.com/hpdiaz2000-ux/medsur-ventas-regionales). Cada mes, un proceso automático pone a competir métodos clásicos de series de tiempo contra un modelo de IA fundacional (Chronos-2), elige el que menos se equivoca, publica el pronóstico en una página nueva del tablero y avisa por correo si la probabilidad de llegar a la meta cae bajo 50 %.

> Datos 100 % ficticios. MedSur es una distribuidora de insumos médicos inventada.

🚧 **En construcción.** El avance día a día está en la [bitácora](BITACORA.md). ¿Primera vez aquí? Lee la [guía del proyecto](GUIA_DEL_PROYECTO.md).

## Lo que muestra la historia (etapa 1)

![Venta mensual total](figuras/01_total_mensual.png)
![Índice estacional](figuras/03_indice_estacional.png)

- **La estacionalidad manda:** abril a septiembre vende entre 12 % y 27 % sobre un mes promedio; noviembre a marzo, entre 24 % y 30 % bajo.
- **El crecimiento se frenó:** +26 % en 2025 y +4 % en 2026 (enero a octubre).
- **Hay ruido real**, sobre todo en Protección, que depende de licitaciones públicas.
- **Pocos datos:** 34 meses cerrados, menos de tres ciclos anuales.

Detalle en [`notebooks/01_exploracion.ipynb`](notebooks/01_exploracion.ipynb).

## Etapas

| | Etapa | Estado |
|---|---|---|
| 1 | Datos y análisis de la historia | ✅ |
| 1b | Bóveda 2027 y cargador mensual | ✅ |
| 2 | La competencia: Holt-Winters, SARIMA, LightGBM, ingenuo estacional y Chronos-2 | ✅ |
| 3 | Pronóstico de 3 a 12 meses con bandas al 80, 90 y 95 % | ✅ |
| 4 | Página Pronóstico en Power BI, con señales de meta por país y canal | 🔄 en curso |
| 5 | Automatización mensual y alerta por correo | ⏳ |
| 6 | Guía "Clásicos contra IA", video y post | ⏳ |

## Cómo correrlo

```bash
pip install -r requirements.txt
python src/generar_boveda.py      # inventa nov-2026 a dic-2027 (una vez)
python src/cargador.py --hasta 2027-03  # libera hasta ese mes
python src/preparar_datos.py
```

### Chronos-2 (la IA) corre en tu PC

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install chronos-forecasting
python src/probar_chronos.py
```
La primera vez descarga el modelo `amazon/chronos-2` desde Hugging Face (≈ 500 MB).

**Autor:** Héctor Díaz · IT Business Partner · Power BI · Ciencia de datos
