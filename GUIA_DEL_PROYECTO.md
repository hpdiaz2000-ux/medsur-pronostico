# Guía del proyecto · cómo está ordenado y por qué

Esta guía explica qué hay en cada carpeta, qué hace cada archivo y en qué orden se usan. Está pensada para alguien que viene de Power BI y Excel, no de programación.

## La idea en una frase

Cada archivo hace **una sola cosa** y le pasa el resultado al siguiente, como una línea de producción. Si algo falla, sabes en qué estación mirar. Y si mañana cambia la fuente de datos (por ejemplo, el ERP de un cliente), se cambia solo esa estación.

## El recorrido de los datos

<img src="figuras/recorrido_datos.png" alt="Recorrido de los datos: Excel original y bóveda, cargador, Excel vigente, preparar datos, competencia, resultados y figuras, Power BI" width="520">

🟦 **Azul:** carpetas con datos · 🟧 **Naranjo:** programas que hacen el trabajo · 🟩 **Verde:** dónde termina, en Power BI · Las flechas punteadas son lo que leerá Power BI.

## Qué hay en cada carpeta

| Carpeta | Qué guarda | Analogía con Power BI | ¿Se toca a mano? |
|---|---|---|---|
| `data/raw/` | El Excel original de MedSur | El archivo de origen que conectas en Power Query | **Nunca.** Si se rompe algo, siempre se puede volver aquí |
| `data/boveda/` | Las ventas inventadas del futuro, guardadas bajo llave | Una tabla que todavía no cargas al modelo | No: la crea `generar_boveda.py` |
| `data/vigente/` | El Excel "al día": base + meses liberados | La tabla ya actualizada después de "Actualizar" | No: la arma `cargador.py` |
| `data/processed/` | Tablas listas para usar (venta mensual, resultados de la competencia) | Las tablas limpias que salen de Power Query | No: las arman los scripts |
| `src/` | Los programas (*source*, código fuente) | Las consultas de Power Query y las medidas DAX | Sí, aquí está la lógica |
| `notebooks/` | Cuadernos con texto, código y gráficos juntos, para explicar y explorar | Una página del informe con notas | Sí, para analizar y enseñar |
| `figuras/` | Imágenes y animaciones que generan los scripts | Las capturas que pegas en una presentación | No: se regeneran solas |
| `.venv/` | El "entorno": las librerías instaladas solo para este proyecto | — | **Nunca.** No se sube a GitHub |

## Qué hace cada programa (`src/`)

| Archivo | Qué hace | Cuándo se corre |
|---|---|---|
| `generar_boveda.py` | Inventa las ventas de nov-2026 a dic-2027 a partir de transacciones reales de 2025, con ruido y dos sorpresas | Una sola vez (ya está hecho) |
| `cargador.py` | Junta la base real con los meses de la bóveda que ya "llegaron". Con `--hasta 2027-06` viaja en el tiempo | Cada mes, o cuando quieras simular otra fecha |
| `preparar_datos.py` | Suma lo facturado por mes: total, categorías, país, canal y cada país y canal, sin el mes incompleto | Después del cargador |
| `probar_chronos.py` | Primera prueba rápida: Chronos-2 contra el ingenuo estacional | Opcional |
| `competencia.py` | La competencia completa: 5 modelos, varias ventanas, errores y animación | Después de preparar los datos |
| `pronosticar.py` | El pronóstico oficial (promedio de Chronos-2 y el ingenuo, 12 meses, bandas 80/90/95 %) y la tabla "¿Quién llega a la meta?" por país y canal | Cada mes, después de preparar los datos |

## Los archivos sueltos de la raíz

| Archivo | Para qué sirve |
|---|---|
| `README.md` | La portada del proyecto en GitHub: qué es y qué resultados tiene |
| `BITACORA.md` | El diario: qué hicimos, qué decidimos y qué aprendimos cada día |
| `GUIA_DEL_PROYECTO.md` | Esta guía |
| `requirements.txt` | La lista de librerías que necesita el proyecto. `pip install -r requirements.txt` las instala todas |
| `.gitignore` | Lo que **no** se sube a GitHub (el entorno `.venv`, archivos temporales) |

## La rutina de cada mes

```
python src/cargador.py           # 1. llega el mes nuevo
python src/preparar_datos.py     # 2. se recalcula la venta mensual
python src/competencia.py        # 3. los modelos vuelven a competir (opcional cada mes)
python src/pronosticar.py        # 4. el pronóstico oficial a 12 meses
```
Más adelante esto lo hará solo la automatización en la nube.

## Cómo leer un script

Cada archivo empieza con un bloque **"QUÉ HACE, EN PALABRAS SIMPLES"**. Después, los pasos van numerados en comentarios (las líneas que empiezan con `#`). Para entender un script no hace falta leer cada línea: basta con leer el bloque inicial y los comentarios numerados.

Tres palabras que aparecen mucho:
- **`import`**: trae una librería, como activar un complemento en Excel.
- **`def nombre(...)`**: define una función, una receta con nombre que se puede usar muchas veces (como una medida DAX).
- **`if __name__ == "__main__":`**: lo que va debajo corre solo cuando ejecutas ese archivo directamente.

## Git en tres comandos

| Comando | Qué hace |
|---|---|
| `git pull` | Trae a tu PC lo último que está en GitHub |
| `git status` | Muestra qué archivos cambiaste |
| `git add . && git commit -m "mensaje" && git push` | Sube tus cambios a GitHub con un mensaje |
