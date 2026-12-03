# Defensa del banco — guía rápida (15 minutos)

Ejecutar todo desde `proyecto_2_grupal`. Primero mostrar lo básico; después los extras.
Las explicaciones completas están en [justifaciones.md](justifaciones.md).

## Antes de empezar

- Disco fijo, protecciones comprobadas y motor detenido antes de cada ensayo.
- Usar el firmware ya probado. Cerrar cualquier otra aplicación que ocupe el puerto.
- Abrir el [artículo](../../articulo/articulo.pdf) y los [resultados](../../articulo/generado/resultados.md).
- Cada comando individual hace **un ensayo**. No repetir campañas completas durante la defensa.
- Las nuevas capturas se guardan aparte, en el lote `defensa_20261202` (excepto las de consola).

## Orden para presentar

| Minutos | Qué mostrar | Qué decir |
|---|---|---|
| 0–3 | Montaje, giro, RPM y dos frenados fijos | «El sensor mide la velocidad y el servo cambia la intensidad del freno». |
| 3–5 | PID y lazo abierto | «El PID corrige según el error; el lazo abierto mantiene un ángulo fijo». |
| 5–7 | Modelo y sintonía | «Identificamos fricción y respuesta del freno. Elegimos BASE por error, cruces y saturación». |
| 7–8 | Muestreo 20/40 ms | «40 ms registró menos error en estas pruebas; no demuestra que sea mejor en todo el rango». |
| 8–9 | Regiones | «Cambia de ganancias según la velocidad; no dio una mejora uniforme». |
| 9–10 | Perturbación +2° | «Añadimos roce mediante una orden programada; el PID compensó parcialmente». |
| 10–12 | Antibloqueo | «Ante una caída excesiva, libera el freno y luego reanuda el PID». |
| 12–13 | Identificación y predicción | «Automatizamos adquisición y ajuste; validamos el modelo en ensayos separados». |
| 13–15 | Conclusiones y preguntas | «El sistema funciona, pero no todos los extras mejoraron el seguimiento». |

## 1. Montaje, giro y frenado

Abrir la consola:

```bash
python banco.py consola --nombre Defensa_20261202
```

Dentro de ella, ejecutar de uno en uno. Esperar a que el disco se detenga entre maniobras:

```text
motor 35
estado
parar
ensayo 35 140
ensayo 35 152
salir
```

Mostrar las RPM, los dos frenados y los CSV/JSON/PNG guardados. **35 % es PWM, no RPM.**
Salir de la consola antes del comando siguiente para liberar el puerto.

## 2. PID frente a lazo abierto

**PID con las ganancias finales:**

```bash
python banco.py control --lote defensa_20261202 --etiqueta pid \
  --motor 35 --rampa 600 --periodo 20 --max-freno 155 \
  --kp 0.00347449 --ki 0.000209939 --kd 0
```

Mostrar referencia, velocidad, error y ángulo. El PID corre en el ESP32 cada 20 ms.
Después del corte espera 300 ms y comienza la rampa de 600 RPM/s desde la velocidad medida.

**Lazo abierto:**

```bash
python banco.py control --lote defensa_20261202 --etiqueta la \
  --motor 35 --rampa 600 --periodo 20 --max-freno 155 --lazo-abierto
```

Mostrar que el ángulo queda fijo. Abrir la tabla final de los resultados: ya tiene tres repeticiones
por modo y dos velocidades. Al nivel bajo el PID tuvo menos error; al alto no hubo ventaja uniforme.

**Para explicar la sintonía:** se estudiaron P, I y D. BASE usa Kp=0,00347449,
Ki=0,000209939 y Kd=0. Ganó entre las variantes que cumplieron los límites en las tres
repeticiones. BASE no significa «ganancias originales».

## 3. Extras: comandos y qué observar

**Muestreo a 40 ms:** comparar con el PID de 20 ms anterior; mismas ganancias.

```bash
python banco.py control --lote defensa_20261202 --etiqueta ts40 \
  --motor 35 --rampa 600 --periodo 40 --max-freno 155 \
  --kp 0.00347449 --ki 0.000209939 --kd 0
```

**Regiones:** mostrar `region` en el CSV: 1 es alta y 0 es baja. El umbral central es 1380 RPM,
con histéresis para evitar cambios por pequeñas fluctuaciones.

```bash
python banco.py control --lote defensa_20261202 --etiqueta reg \
  --motor 35 --rampa 600 --periodo 20 --max-freno 155 \
  --kp 0.00347449 --ki 0.000209939 --kd 0 --regiones
```

**Perturbación:** mostrar `perturbacion_deg=2` desde un segundo después del inicio de la rampa,
mientras el PID pida freno. No intervenir con la mano.

```bash
python banco.py control --lote defensa_20261202 --etiqueta pert2 \
  --motor 35 --rampa 600 --periodo 20 --max-freno 155 \
  --kp 0.00347449 --ki 0.000209939 --kd 0 \
  --perturbacion 2 --perturbacion-inicio 1000
```

**Antibloqueo:** si dispara, mostrar `antibloqueo=1`, freno a 90° y acción cero durante unos
160 ms; después reanuda. **Libera el freno: no lo aprieta más.**

```bash
python banco.py control --lote defensa_20261202 --etiqueta ab \
  --motor 35 --rampa 600 --periodo 20 --max-freno 155 \
  --kp 0.00347449 --ki 0.000209939 --kd 0 --antibloqueo
```

Puede no activarse en una ejecución nueva. Mostrar lo ocurrido y, para explicar el disparo previo,
abrir la captura `6f0346ac` del lote `antibloqueo_rampa600_20261202`. No forzar la activación.

**Identificación:** mostrar el flujo `banco.py pid → modelo → predecir` y sus datos guardados.
No rehacer toda la campaña. Para predecir el LA recién medido, reemplazar `RUTA_DEL_CSV_LA`
por la ruta que imprimió el paso 2:

```bash
python banco.py predecir --archivo RUTA_DEL_CSV_LA --sin-abrir-grafica
```

Abrir el PNG de predicción generado. La predicción guardada del ensayo `3b0bba8f` tuvo
RMSE 123,7 RPM (6,8 %); una captura nueva puede dar otro resultado.

## 4. Resultados que debemos saber explicar

Medias de tres repeticiones por condición; IAE en RPM·s. Ver detalles en los resultados.

| Comparación | IAE | Conclusión |
|---|---|---|
| 20 ms / 40 ms | 248 / 225 | Menor error registrado a 40 ms; no superioridad general. |
| PI fijo / regiones | 248 / 268 | Las regiones funcionaron, pero no mejoraron uniformemente. |
| Sin perturbación / +2° / +3° | 248 / 311 / 367 | Compensación parcial; volver a la banda del error previo no es recuperar la rampa. |
| Sin antibloqueo / con antibloqueo | 190 / 209 | Una activación en cada habilitado; liberó y reanudó, pero no mejoró el seguimiento. |

**Límite común:** las RPM iniciales variaron. Son comparaciones descriptivas, no prueba de
superioridad estadística. El antibloqueo es simplificado: no medimos deslizamiento vehicular
ni distinguimos bloqueo físico de ruido solo con su activación.

## 5. Cierre

«Ejecutamos PID digital, registramos señales y comparamos configuraciones. Elegimos las ganancias
con un criterio explícito. Los extras se implementaron y midieron, aunque no todos mejoraron el
seguimiento. Frenar antes, por sí solo, no demuestra mejor control».

Si algo difiere en vivo, conservar la captura y revisar JSON/serial; una captura anterior explica
lo ya medido, pero no sustituye la demostración funcional. Priorizar lo básico si falta tiempo.

El contexto del montaje ya está incorporado, incluida la fijación con silicón confirmada por el
grupo y el contrapeso de MDF en la cara opuesta. Para el cierre quedan la demostración, comprobar
la protección de partes móviles y crear la etiqueta de entrega, a cargo del usuario. La integración
sigue el flujo rama de trabajo → development → master. No se han documentado
una guarda física ni protecciones eléctricas adicionales; el límite de PWM del ensayo PID es 40 %,
mientras la consola manual conserva el rango nominal de 0–100 %.
[Tabla completa de requisitos y pendientes](cobertura_entrega.md).
