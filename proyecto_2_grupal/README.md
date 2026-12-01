# 1. Proyecto Grupal 2: banco de frenado

CE 1110, II semestre 2026. Disco movido por un motor CD, frenado por un servo MG90S con goma y
medido con un *LM393 Motor Speed Measuring Sensor Module* (horquilla óptica) sobre un disco de
20 ranuras; un ESP32 registra y controla con PID la velocidad durante el frenado. Entrega y
defensa: **2 de diciembre de 2026**, 23:50.
[Enunciado](ENUNCIADO.md).

| Documento | Para qué |
|---|---|
| [Ejecución, capturas y gráficas](docs/04_capturas_y_graficas.md) | Comandos, resumen del CSV, PNG automático, valores efectivos y pruebas |
| [Conexiones](docs/02_conexiones.md) | Componentes y pinout |
| [Ensayos y modelo](docs/05_ensayos_y_modelo.md) | Campaña de identificación (`banco.py pid`) y modelo físico de la planta (`banco.py modelo`) |
| [Flujo](docs/03_flujo.md) | Cómo funciona: bloques, firmware, ensayo y datos |
| [Control PID](docs/06_control_pid.md) | Ley de control, ganancias, cómo correrlo, campañas, mejoras y protocolo |
| [Artículo](articulo/README.md) | Artículo IEEE en LaTeX; números y figuras generados desde `datos/` |
| [Capturas originales y figuras](datos/) | CSV, JSON y PNG de los tres ensayos recientes |

~~~text
banco.py        entrada única: preparar, compilar, flashear, consola, graficar, pid, modelo, monitor, pruebas, limpiar
firmware/       ESP-IDF 5.5.5 (src, include, tests en PC)
herramientas/   consola, campañas de identificación y control, análisis CSV, gráficas Python y modelo_planta.m
datos/          capturas de la consola (CSV + JSON + PNG) y campañas en datos/<campaña>/ con su modelo
articulo/       artículo IEEE (LaTeX) y generar.py, que toma sus números de datos/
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
