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

## 01-dic-2026 · Etapa 1b: bóveda 2027 y cargador mensual

**Hicimos**
- `src/generar_boveda.py`: inventa las ventas del 11-nov-2026 a dic-2027 tomando las transacciones reales del mismo mes de 2025, corridas 1 o 2 años y escaladas por categoría (ritmo 2026 × supuesto 2027 × ruido ±8 %). Incluye cotizaciones, notas de crédito, gastos y metas 2027 (+6 %). Todos los supuestos quedan en la hoja *Supuestos* de la bóveda.
- Dos sorpresas que ningún modelo puede ver: licitación grande de Protección en Chile en mayo 2027 (+45 %) y un distribuidor mediano de Infusión que deja de comprar desde septiembre 2027.
- `src/cargador.py`: arma `data/vigente/MedSur_Regional.xlsx` = base + bóveda hasta el último día del mes elegido. Lo pedido antes del corte pero facturado después aparece abierto, como en la vida real. Con `--hasta AAAA-MM` funciona como máquina del tiempo para demos.
- `src/preparar_datos.py` ahora lee la base vigente y toma la fecha de corte desde la hoja *Info*.

**Decidimos**
- El futuro se inventa desde transacciones reales de 2025 y no desde una fórmula, para no regalarle la competencia a ningún modelo.
- Las metas de todo 2027 se cargan desde el inicio (en una empresa se conocen en enero).

**Resultado del ensayo** (cargando hasta dic-2027): la venta 2027 queda plana contra 2026 (US$ 9,97 M contra 9,93 M) mientras la meta sube 6 % a US$ 11,0 M. Si los modelos lo detectan a tiempo, la alerta debería saltar durante el segundo semestre.

## 01-dic-2026 · Etapa 2: primer veredicto de Chronos-2 (corrido en el PC de Héctor)

**Prueba:** los modelos ven hasta mayo 2026 y pronostican junio a noviembre 2026 sin verlos. Chronos-2 (`amazon/chronos-2`, sin entrenar con nuestros datos) contra el ingenuo estacional (repetir el mismo mes del año anterior).

| Serie | Chronos-2 (MAPE) | Ingenuo estacional (MAPE) | Real dentro de la banda 80 % | Gana |
|---|---|---|---|---|
| Curación | 26,1 % | 25,7 % | 5 de 6 | Ingenuo |
| Diagnóstico | 19,3 % | 18,1 % | 5 de 6 | Ingenuo |
| Infusión | 15,4 % | 22,6 % | 6 de 6 | Chronos-2 |
| Inyección | 9,3 % | 24,0 % | 6 de 6 | Chronos-2 |
| Protección | 22,5 % | 24,8 % | 4 de 6 | Chronos-2 |
| Total regional | 14,8 % | 21,6 % | 6 de 6 | Chronos-2 |

**Aprendimos**
- Chronos-2 gana en 4 de 6 series y baja el error del total de 21,6 % a 14,8 %. Donde más gana es en Inyección (9,3 % contra 24,0 %), la serie que cae en 2026: el ingenuo repite el año pasado y la IA se da cuenta de la caída.
- En Curación y Diagnóstico, las series más chicas, el ingenuo gana por poco.
- La banda del 80 % contuvo el valor real 32 de 36 veces (89 %): la incertidumbre que entrega es honesta, incluso algo conservadora.
- Ojo: es una sola ventana de 6 meses. Falta el backtesting walk-forward con varios puntos de corte y sumar Holt-Winters, SARIMA y LightGBM antes de declarar un ganador.
- La primera corrida tardó ≈ 10 minutos por la descarga del modelo; las siguientes, segundos.

## 02-dic-2026 · Etapa 2: la competencia completa (walk-forward, corrida en el PC de Héctor)

**Prueba:** 5 modelos, 6 puntos de corte (nov-2025 a may-2026), cada uno pronostica 6 meses hacia adelante sin verlos. Error (MAPE) del **total regional** según cuántos meses hacia adelante pronostica (h):

| Meses adelante | Chronos-2 | Holt-Winters | Ingenuo estacional | LightGBM | SARIMA |
|---|---|---|---|---|---|
| 1 | **16,3 %** | 20,9 % | 19,7 % | 25,2 % | 23,0 % |
| 2 | **14,0 %** | 15,5 % | 15,8 % | 23,1 % | 18,9 % |
| 3 | 19,2 % | 15,8 % | 16,7 % | **13,7 %** | 16,9 % |
| 4 | 21,0 % | 19,2 % | **17,5 %** | 23,9 % | 18,7 % |
| 5 | 22,0 % | 20,6 % | 18,9 % | **13,4 %** | 17,4 % |
| 6 | 23,7 % | 24,9 % | 21,6 % | **12,8 %** | 17,5 % |
| Promedio simple | 19,4 % | 19,5 % | **18,4 %** | 18,7 % | 18,7 % |

**Aprendimos**
- En el total regional nadie le gana con claridad al ingenuo estacional: todos quedan entre 18 % y 19,5 % de error promedio. Con solo 35 meses de historia, repetir el año pasado es una vara difícil.
- Chronos-2 es el mejor a 1 y 2 meses: la IA lee bien el ritmo reciente, pero se va desviando más lejos.
- LightGBM es el más irregular: el peor a 1, 2 y 4 meses y el mejor a 3, 5 y 6. No es confiable solo.
- El primer veredicto (Chronos 14,8 % contra 21,6 %) era una sola ventana: con varias ventanas la ventaja se achica. Por eso se hace walk-forward.
- Idea para la etapa 3: probar un **promedio de modelos** (ensamble) y elegir el ganador **por categoría**, no uno solo para todo.

**Pendiente:** la tabla por categoría (`competencia_resumen.csv`).

## 03-dic-2026 · Etapa 2: ganador por categoría

Error promedio (MAPE) de 1 a 6 meses, walk-forward con 6 puntos de corte:

| Categoría | Chronos-2 | Holt-Winters | Ingenuo | LightGBM | SARIMA | Gana |
|---|---|---|---|---|---|---|
| Curación | 26,2 | 25,9 | **23,1** | 27,9 | 26,8 | Ingenuo |
| Diagnóstico | **17,5** | 21,4 | 20,4 | 18,9 | 19,7 | Chronos-2 |
| Infusión | **20,2** | 23,0 | 22,6 | 22,3 | 23,6 | Chronos-2 |
| Inyección | **15,7** | 28,4 | 26,3 | 25,7 | 36,5 | Chronos-2 |
| Protección | 25,9 | 29,6 | **23,4** | 27,8 | 25,6 | Ingenuo |
| Total regional | 19,4 | 19,5 | **18,4** | 18,7 | 18,7 | Ingenuo |

**Aprendimos**
- Chronos-2 gana en 3 de 5 categorías y, mirando de 1 a 3 meses, gana en 5 de 6 series.
- Inyección es la categoría que cayó en 2026: los clásicos que "copian el año pasado" fallan (26–36 %) y Chronos-2, que lee el ritmo reciente, queda en 15,7 %. La IA brilla cuando el negocio cambia.
- Curación y Protección tienen una temporada estable: repetir el año pasado (ingenuo) es lo mejor.
- De 4 a 6 meses no hay un ganador único (ingenuo, SARIMA, LightGBM o Chronos según la serie).

**Decisión para la etapa 3:** probar un ensamble (promedio de los mejores modelos) contra el ganador por categoría, usando `competencia_pronosticos.csv`.

## 03-dic-2026 · Etapa 2 cerrada: el equipo le gana a cualquier modelo solo

Con `competencia_pronosticos.csv` se probaron "equipos" de modelos: promediar sus pronósticos mes a mes. Error promedio en las 6 series:

| Opción | Error promedio |
|---|---|
| **Chronos-2 + Ingenuo (promedio de los dos)** | **17,0 %** |
| Chronos-2 + Ingenuo + SARIMA | 18,0 % |
| Promedio de los 5 | 18,8 % |
| Ganador por categoría (elegido sin ver la ventana que se evalúa) | 20,0 % |
| Chronos-2 solo (mejor modelo individual) | 20,2 % |
| Ingenuo estacional solo | 22,4 % |

**Aprendimos**
- La pareja IA + clásico baja el error de 20,2 % a 17,0 %: se equivocan en direcciones distintas y al promediarlos los errores se compensan.
- Es la mejor o casi la mejor en todas las series; en Infusión baja a 13,3 % y en Diagnóstico a 14,6 %.
- Elegir "el ganador de cada categoría" no ayuda (20,0 %): lo que ganó en el pasado no siempre gana en la ventana siguiente.
- La banda de 80 % de Chronos-2 contuvo al valor real el 89,9 % de las veces: es algo prudente (más ancha de lo necesario), lo que es preferible a quedarse corta.

**Decisión:** el pronóstico oficial será el promedio de Chronos-2 y el ingenuo estacional. La historia cambia de "Clásicos contra IA" a "Clásicos **con** IA".

## 03-dic-2026 · Etapa 3: primer pronóstico oficial (corrido en el PC de Héctor)

`python src/pronosticar.py` con Chronos-2 real. Horizonte: dic-2026 a nov-2027.

| Serie | Últimos 12 meses reales (MM USD) | Pronóstico 12 meses (MM USD) | Variación |
|---|---|---|---|
| Curación | 0,91 | 0,93 | +2,4 % |
| Diagnóstico | 0,76 | 0,80 | +4,9 % |
| Infusión | 3,79 | 4,06 | +7,2 % |
| Inyección | 0,57 | 0,64 | +11,5 % |
| Protección | 3,75 | 3,73 | −0,5 % |
| **Total regional** | **9,79** | **10,25** | **+4,8 %** |

**Aprendimos**
- Las metas 2027 suben 6 %: el total (+4,8 %) y varias categorías quedan justas o bajo la meta. Eso alimentará la señal en la etapa 4.
- Las bandas mensuales son anchas (±37 % a ±52 % en la de 80 %). Se revisó contra la competencia: el error real del equipo en un mes suelto fue menor a 31–48 % en 8 de cada 10 casos. Las bandas son honestas: la venta de un mes es volátil.
- Para la meta conviene mirar el acumulado del año, no el mes: los errores de cada mes se compensan y la incertidumbre del total anual es mucho menor.
- La bóveda tiene el 2027 "real": con el cargador (`--hasta`) se podrá ver mes a mes si el pronóstico acertó.

## 03-dic-2026 · Etapa 4 (datos): ¿quién llega a la meta? (Chronos-2 real, PC de Héctor)

Decisión de Héctor: la señal va por **región, país y canal** (donde están las metas; los premios se pagan por cumplir el 100 %). Las categorías quedan como información, sin señal. Formato elegido: barra con rango contra la meta + "cuánto falta por mes"; la probabilidad va en palabras al pasar el mouse.

Próximos 12 meses (dic-2026 a nov-2027), confianza 80 %:

| | Cumplimiento | Falta por mes (miles USD) | Probabilidad de llegar al 100 % | Señal |
|---|---|---|---|---|
| Total regional | 93 % | 61 | 2 de cada 10 | Vigilar |
| Chile | 104 % | sobran 18 | 7 de cada 10 | Sobre meta |
| Argentina | 95 % | 7 | 4 de cada 10 | Vigilar |
| Perú | 71 % | 93 | menos de 1 de cada 10 | En riesgo |
| Distribuidor | 102 % | sobran 7 | 6 de cada 10 | Sobre meta |
| Directo | 91 % | 15 | menos de 1 de cada 10 | En riesgo |
| Compra pública | 76 % | 67 | 1 de cada 10 | En riesgo |

**La historia:** la región no llega por Perú (71 %; en los últimos 12 meses cumplió 71 % y su Compra pública solo 42 %). Chile y el canal Distribuidor sostienen el resultado.

## 04 y 10-dic-2026 · Etapa 4 (Power BI): la página Pronóstico toma forma

**Hicimos**
- `pronosticar.py` guarda también `pronostico_powerbi.xlsx` (hojas *Pronostico* y *Senales*), con fechas en formato fecha y sin bandas negativas. Power BI lee el Excel y no el CSV, para evitar el problema de coma y punto decimal.
- La página *Pronostico* se duplicó desde *Rentabilidad* (encabezado, navegación y botón de modo claro/oscuro) y se le quitaron los gráficos.
- Fondos nuevos `Fondo_4_Pronostico_Claro/Oscuro_v1.png` (1920 × 1080): 4 tarjetas, *Historia, pronóstico y meta*, *¿Quién llega a la meta?*, *Venta esperada por categoría* y la leyenda fija *Cómo leer las señales*. Se cambió la imagen de los objetos *Fondo Claro* y *Fondo Oscuro* en vez de borrarlos, para que el botón de la luna siga funcionando.
- Selectores del encabezado:
  - **País:** se reutiliza el selector con banderas (`Selector País[Opción]`). Solo cambió la medida `Pron País`, así que no se tocó nada de las otras páginas.
  - **Horizonte** (3, 6, 9 y 12 meses) y **Confianza** (80, 90 y 95 %): tablas nuevas `Selector Horizonte` y `Selector Confianza`, desconectadas y ordenadas por su número. Se les quitó la sincronización con las otras páginas.
- Medidas en la carpeta *8 Pronóstico*:
  - `Pron Venta`, `Pron Meta`, `Pron Cumplimiento`, `Pron Brecha` y `Pron Probabilidad`, que leen la tabla *Senales* según serie, horizonte y confianza.
  - `Graf Real`, `Graf Pronóstico`, `Graf Mínimo`, `Graf Máximo` y `Graf Meta`, para el gráfico.
- **4 tarjetas KPI**, copiadas de Rentabilidad para heredar el estilo y el color con `fx`. Total regional, 12 meses, 80 %: US$ 10.253.577 contra una meta de US$ 10.985.200, cumplimiento esperado del 93 % y "llega 2 de cada 10 veces · difícil".
- **Gráfico *Historia, pronóstico y meta*:** líneas nativas (Real, Pronóstico y Meta con guiones) y la banda de confianza dibujada con *Barras de error → Banda de error* sobre el pronóstico.

**Aprendimos**
- El 93 % y el "2 de cada 10" no se contradicen. El primero es el escenario más probable; el segundo es cuánta parte de los futuros posibles supera la meta.
- La confianza solo cambia el ancho de la banda. El pronóstico, el cumplimiento y la probabilidad no cambian.
- Una coma al final del formato (`"US$" #,0,`) divide por mil: así apareció "US$ 10.985" en la tarjeta de meta.
- Al duplicar una página, los selectores quedan sincronizados con la original. Antes de cambiarles el campo hay que desmarcar la sincronización, o el cambio se pasa a la otra página.

**Pendiente (etapa 4)**
- Tabla *¿Quién llega a la meta?*: barra con rango contra la meta, falta por mes y la probabilidad al pasar el mouse.
- *Venta esperada por categoría*.
- Marcadores de modo claro y oscuro propios de esta página y navegación.
- Borrar *Página 1* y la tabla `Selector País Pron`, que quedó sin uso.

## 11-dic-2026 · Etapa 4 (Power BI): la página Pronóstico completa (v31)

**Hicimos**
- **Tarjeta de probabilidad rediseñada:** muestra **20 %** con una barra que se llena y la palabra *baja / media / alta* en color (rojo, ámbar o verde). La barra es una imagen SVG que genera la medida `Pron Prob Barra` (categoría de datos *URL de imagen*), la misma técnica del globo del selector de País. La frase "llega 2 de cada 10 veces" quedó en el tooltip.
- **¿Quién llega a la meta?:** gráfico de barras horizontales nativo, con las medidas `Quién *`.
  - Con País = Todos muestra el total regional, los 3 países y los 3 canales. Con un país elegido muestra ese país y sus 3 canales.
  - Color de la barra según la señal (`Quién Color` con *fx*), rango con *Barras de error* (con marcadores en los extremos) y línea constante *Meta* en 100 %.
  - Etiqueta en la base de cada barra: "93 % faltan 61 k/mes".
- **Venta esperada por categoría:** tabla nativa con Categoría, Últimos meses, Próximos meses, Variación (▲▼ con un decimal) y un minigráfico de *Tendencia* (`Cat Tarjeta` por mes) en el azul del pronóstico (#12239E).
- Pruebas por país (12 meses, 80 %):

| País | Cumplimiento | Probabilidad |
|---|---|---|
| Todos | 93 % | 20 % · baja |
| Chile | 104 % | 65 % · alta |
| Argentina | 95 % | 38 % · media |
| Perú | 71 % | 0 % · baja |

**Decidimos**
- La probabilidad se muestra como porcentaje con barra, no como "X de cada 10": la frase se confundía con el 80 % de confianza.
- Rojo, ámbar y verde quedan **solo** para la señal de meta. Las categorías no tienen meta, así que usan los colores de la historia (celeste = real, azul oscuro = pronóstico) y las flechas ▲▼ van en gris.
- Se descartaron para categorías las columnas agrupadas (colores fuera de la regla) y la tarjeta múltiple nativa (el ancho mínimo de las tarjetas no deja ver las 5 en el recuadro).

**Aprendimos**
- El color depende del rango y no solo del porcentaje: Argentina | Compra pública (76 %) sale ámbar porque su rango es ancho y alcanza el 100 %; Argentina | Directo (84 %) sale rojo porque su rango es angosto.
- Perú | Compra pública llega solo al 32 % de su meta: explica casi toda la brecha de Perú y, con ella, la de la región.
- Si una medida del tooltip devuelve un valor para filas sin barra, el gráfico las muestra vacías: `Quién Orden` devuelve BLANK cuando no hay cumplimiento.
- `HASONEVALUE(mes)` permite que una misma medida dé el total en el número y el valor mensual en la mini línea.
- Al ordenar por una columna de texto ("▲ +11,5 %"), el orden es alfabético y no numérico.

**Pendiente (etapa 4)**
- Marcadores de modo claro y oscuro de esta página, botón de la luna y navegación (incluir *Pronóstico* en el navegador).
- Borrar *Página 1* y la tabla `Selector País Pron`.
- Publicar en *Mi área de trabajo* reemplazando el informe, para mantener el link público.
