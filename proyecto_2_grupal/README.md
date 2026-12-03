# 1. Proyecto Grupal 2: banco de frenado

CE 1110, II semestre 2026. Disco movido por un motor CD, frenado por un servo MG90S con esponja y
medido con un *LM393 Motor Speed Measuring Sensor Module* (horquilla óptica) sobre un disco de
20 ranuras; un ESP32 registra y controla con PID la velocidad durante el frenado. El enunciado
indica entrega y defensa el **2 de diciembre de 2026**, con entrega de archivos a las 23:50.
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

Banco construido e identificado con 32 ensayos, incluidos cuatro de validación independiente.
El firmware ejecuta PID con anticipación del modelo y anti-windup; la selección experimental final
es PI (Kd = 0), tras estudiar Kp, Ki y Kd. El lote `entrega_20261202` reúne tres repeticiones por
variante de Ki/Kd y la comparación de lazo abierto frente a PID a dos velocidades, tres veces por
condición. También hay mediciones de muestreo a 20/40 ms, control por regiones, perturbaciones y
antibloqueo simplificado, además de una predicción sobre datos nuevos.

Los resultados muestran menor error medio del PID al nivel bajo y ninguna ventaja uniforme al
alto; las RPM iniciales presentan dispersión. Las regiones y el antibloqueo funcionan sin mejorar
uniformemente el seguimiento, y las perturbaciones muestran compensación parcial. El
[artículo](articulo/articulo.pdf) y el [resumen de resultados](articulo/generado/resultados.md)
explican estos límites. Materiales, fijación y protecciones documentadas: [montaje](docs/01_conexiones.md).
La [cobertura de entrega](docs/interno/cobertura_entrega.md) distingue evidencias, limitaciones
experimentales, demostración física y cierre de Git.

El [escalón histórico](tarea_2/evidencias/banco_anterior/escalon_02.csv) es del banco anterior
(TCRT5000, 10 marcas): sirve como referencia de la Tarea 2, no para identificar el banco actual.

Organización por lote, tres repeticiones de sintonía y qué conservar o limpiar:
[ejecución §3.8](docs/03_ejecucion.md#38-organización-por-lote-y-conservación-de-evidencia).
