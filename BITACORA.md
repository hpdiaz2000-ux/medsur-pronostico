# Bitácora · MedSur Pronóstico

## 01-dic-2026 · Planificación y etapa 1

**Decidimos**
- Historia del proyecto: clásicos de series de tiempo contra IA fundacional, con datos de negocio.
- Competidores: Holt-Winters, SARIMA, LightGBM con rezagos, ingenuo estacional (vara mínima) y Chronos-2. Fuera: ARIMA (no ve estacionalidad) y red neuronal propia (necesita cientos de puntos).
- Selector de horizonte de 3 a 12 meses y de confianza 80/90/95 %; pronóstico rodante que avanza solo cada mes.
- Señal por categoría: **En riesgo** (brecha mayor que el error) · **Vigilar** (brecha menor que el error) · **Sobre meta**.
- Alerta por correo si la probabilidad de llegar a la meta cae bajo 50 %.
- Automatización en la nube (GitHub Actions en el demo): el cliente no instala nada.
- 2027 ficticio guardado en una "bóveda" y liberado de a un mes por un cargador independiente, para que los modelos nunca vean el futuro.
- Repositorio propio para el pronóstico; el tablero sigue siendo uno solo, con una cuarta página.

**Hicimos**
- `src/preparar_datos.py`: venta facturada mensual (fecha de factura), total y 5 categorías, solo meses cerrados (ene-2024 a oct-2026). Noviembre 2026 queda fuera porque el corte es el día 10.
- `notebooks/01_exploracion.ipynb`: tendencia, índice estacional, descomposición STL, fuerza de cada pieza, prueba ADF y crecimiento.

**Aprendimos**
- Estacionalidad fuerte (0,53 a 0,75): abril a septiembre sobre el promedio; noviembre a marzo bajo.
- Tendencia débil y frenándose (+26 % en 2025, +4 % en 2026): conviene Holt-Winters con tendencia amortiguada.
- Inyección es la serie más difícil (estacionalidad 0,53 y cae 11 % en 2026); Protección es la más ruidosa (licitaciones).
