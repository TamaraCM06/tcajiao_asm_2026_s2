# 1. Proyecto Grupal 2: banco de frenado

CE 1110, II semestre 2026. Disco movido por un motor CD, frenado por un servo MG90S con goma y
medido con un *LM393 Motor Speed Measuring Sensor Module* (horquilla óptica) sobre un disco de
20 ranuras; un ESP32 registra y controla con PID la velocidad durante el frenado. Entrega y
defensa: **2 de diciembre de 2026**, 23:50.
[Enunciado](docs/referencias/enunciado.md).

| Documento | Para qué |
|---|---|
| [1. Conexiones](docs/01_conexiones.md) | Componentes y pinout |
| [2. Flujo](docs/02_flujo.md) | Cómo funciona: bloques, firmware, ensayo, PID y datos |
| [3. Ejecución](docs/03_ejecucion.md) | Instalación, todos los comandos, dónde queda cada evidencia y pruebas |
| [4. Ensayos y modelo](docs/04_modelo.md) | Campaña de identificación y modelo físico de la planta |
| [5. Control PID](docs/05_control.md) | Ley de control, ganancias, campañas, mejoras y protocolo |
| [Artículo](articulo/README.md) | Artículo IEEE en LaTeX; números y figuras generados desde `datos/` |
| [Referencias](docs/referencias/) | Enunciado del proyecto |

~~~text
banco.py        entrada única: preparar, compilar, flashear, consola, pid, modelo, control, predecir, pruebas...
firmware/       ESP-IDF 5.5.5 (src, include, tests en PC)
herramientas/   consola, campañas de identificación y control, métricas, gráficas y modelo_planta.m
datos/          capturas (CSV + JSON + PNG) y campañas en datos/<campaña>/ con su modelo y control
articulo/       artículo IEEE (LaTeX) y generar.py, que toma sus números de datos/
docs/           documentación (01-05), referencias/ (enunciado) e interno/ (guía del banco y de la defensa)
tarea_2/        Tarea 2 entregada (informe, código y su enunciado), independiente del resto
salidas/        todo lo generado (ignorado por git)
~~~

## 1.1. Estado

Banco construido, identificación de 32 ensayos con modelo validado, PID en el firmware con
anticipación y anti-windup, campaña A-F y estudio de Kp con datos. Implementados y probados en la PC
(falta medirlos en el banco): estudio de Ki/Kd, comparación final de lazo abierto frente a PID,
regiones de operación, rechazo de perturbaciones, antibloqueo simplificado y predicción de ensayos
nuevos. El [artículo](articulo/README.md) toma sus tablas de `datos/` y reserva el espacio de lo que
falta medir; el resumen de todas las campañas queda en `articulo/generado/resultados.md`.

El [escalón histórico](tarea_2/evidencias/banco_anterior/escalon_02.csv) es del banco anterior
(TCRT5000, 10 marcas): sirve como referencia de la Tarea 2, no para identificar el banco actual.

Organización por lote, tres repeticiones de sintonía y qué conservar o limpiar:
[ejecución §3.8](docs/03_ejecucion.md#38-organización-por-lote-y-conservación-de-evidencia).
