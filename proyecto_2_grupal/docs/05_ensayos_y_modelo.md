# Ensayos en el banco y modelo de la planta

Ensayos de lazo abierto para identificar la planta (§2.2 y §2.3 del enunciado) y el modelo que sale
de ellos, con dos comandos: `banco.py pid` en el banco y `banco.py modelo` en la computadora con
MATLAB. Instalación y flasheo: [ejecución, capturas y gráficas](04_capturas_y_graficas.md).

## Antes de empezar

- Firmware actual flasheado (`python banco.py flashear`).
- ENA del L298N sin jumper, servo con su fuente de 5 V, todos los GND unidos ([conexiones](02_conexiones.md)).
- Disco fijo y protegido; goma sin rozar en la posición liberada (girar el disco a mano).
- Ninguna otra consola o monitor abierto en el puerto.

## 1. Campaña: `python banco.py pid`

El disco empieza a moverse por sí solo a 18,5 % de motor. Para la campaña se usa 20–40 %,
porque se observaron medidas irregulares a 42,5 %. La goma empieza a tocar a 133° y 159°
es el último ángulo antes de que el montaje prense el disco. Los porcentajes
son ciclos de trabajo PWM, medidos con la fuente usada en esas pruebas. Mantener su tensión
durante la campaña. Estos rangos se aplican a la campaña; el firmware conserva 0–100 % y 0–180°
para las pruebas manuales.

Para recoger los datos del montaje actual sin mezclar campañas anteriores:

```powershell
python banco.py pid --nombre identificacion_acrilico_20_40
```

1. **Barrido de velocidad.** Gira el disco a 20, 25, 30, 35 y 40 % de motor.
   Incluye los extremos del rango y tres puntos intermedios. Cada uno se mantiene hasta
   cumplir **el mismo criterio de estabilidad que el ENSAYO del firmware**: 5 lecturas dentro de ±7 %
   de una referencia, una cada 500 ms (los valores se leen del CONFIG de la placa). Muestra la meseta
   de cada porcentaje; si alguno no se estabiliza antes del límite de impulso, lo marca.
2. **Elige las dos velocidades**: la alta es el mayor %, la baja es la meseta más cercana al 60 % de
   la alta. Enter acepta; también se pueden escribir otras (`40 25`). No se supone que el
   porcentaje PWM sea proporcional a las RPM. Quedan en `niveles.json`.
3. **Ensayos del plan.** Antes de cada uno espera a que el disco esté **detenido** y a que se
   presione **Enter** (`s` salta, `q` termina). Cada ENSAYO pasa por el detector de estabilidad del
   firmware antes de cortar el motor y grabar; se ve su avance (`estabilidad 3/5`). Al cerrar,
   muestra pendientes y tiempo de parada y guarda la gráfica PNG junto al CSV. No tocar el banco
   mientras corre.
4. **Al completar todos**, ofrece construir el modelo (paso 2).

Si se interrumpe, volver a correr `python banco.py pid`: reutiliza las velocidades elegidas y sigue
con los ensayos que faltan (conservar el mismo `--nombre`). Opciones: `--alto 40 --bajo 25`
salta el barrido; `--nombre otra` guarda en otra carpeta; `--plan archivo.csv` usa otro plan;
`--motor 20 27.5 35 40` cambia sus puntos. En los comandos los decimales llevan punto.
Se rechazan porcentajes fuera de 20–40 %, incluso si vienen de un `niveles.json` anterior;
el porcentaje alto debe ser mayor que el bajo. Para la primera campaña conviene realizar
el barrido completo para observar las mesetas del montaje.

| Grupo | Velocidad | Freno | Repeticiones | Para qué |
|---|---|---|---|---|
| `caida_libre` | alta y baja | liberado (90°) | 3 c/u | Desaceleración solo por fricción |
| `freno_maximo` | alta y baja | 159° | 3 c/u | Máximo útil medido antes de prensar |
| `escalones` | alta | 133°, 135° | 2 c/u | Inicio del contacto y freno leve |
| `escalones` | alta | 140°, 145°, 150°, 155° | 2 c/u | Modelo: ganancia y retardo por ángulo |
| `escalones` | baja | 140°, 150° | 2 c/u | Modelo a la otra velocidad |
| `validacion` | alta y baja | 142°, 152° | 1 c/u | **Validación**: no se usan para ajustar |

`MAXIMO` en el plan corresponde a 159°, independientemente del límite nominal del firmware.
`LIBERADO` conserva la posición de la placa (90°); no se usa 133° para acelerar ni para la caída
libre porque allí ya hay contacto. Antes de mover el motor se validan los ángulos del plan contra
la configuración de la placa y el rango útil. Las caídas libres son la excepción al intervalo
133–159° y deben usar la posición liberada.

Son 32 ensayos; la mayoría dura pocos segundos (la captura se cierra cuando el disco lleva 1 s
detenido). El motor puede acelerar hasta 60 s; el barrido reserva 0,5 s antes de ese corte.
Después de cortar el motor, cada captura admite hasta 60 s adicionales. La espera del script
contempla ambas etapas y 2 s de margen para recibir el cierre. El plan está en
`herramientas/plan_identificacion.csv`: para cambiar ángulos, repeticiones o duración se edita ese archivo.

```text
datos/identificacion_acrilico_20_40/
├── indice.csv                                  un renglón por ensayo (todos los grupos)
├── niveles.json                                velocidades elegidas y meseta de cada %
├── velocidad/     vel_m40_r01.csv              barrido: tiempo_s,rpm
├── caida_libre/   caida_alto_m40_f90_r01.csv   + .json + .png
├── freno_maximo/  fmax_bajo_m25_f159_r02.csv   + .json + .png
├── escalones/     esc_alto_m40_f145_r01.csv    + .json + .png
├── validacion/    val_bajo_m25_f152_r01.csv    + .json + .png
└── modelo/        modelo.json, tablas y figuras (paso 2)
```

Nombre: `<tipo>_<nivel>_m<motor>_f<freno>_r<repetición>`; nivel es `alto` o `bajo`, motor en % y
freno en grados. Un reintento no pisa el anterior: queda como `..._r01_intento2`. El CSV y el JSON
tienen el mismo formato que los de la consola; `indice.csv` lleva grupo, nivel, repetición, motor,
freno, archivo, si quedó completo, RPM al cortar y motivo.

## 2. Modelo: `python banco.py modelo`

La identificación actual y el ensayo en lazo cerrado se describen en
[modelo ajustado y control PID](06_control_pid.md). La versión actual utiliza una
curva de frenado por tramos y tiempos efectivos por nivel de velocidad; la
transferencia lineal exportada es un equivalente nominal.

Para esta campaña: `python banco.py modelo --nombre identificacion_acrilico_20_40`.

Corre `herramientas/modelo_planta.m` en MATLAB sin abrir la interfaz (si no hay MATLAB, en GNU
Octave) sobre `datos/identificacion` (`--nombre` para otra campaña). Desde MATLAB también se puede
ejecutar `modelo_planta` dentro de `herramientas/`. Solo usa funciones base, sin toolboxes.

```text
dw/dt = -(c + b·w) - k·max(0, θ - θ_contacto)      θ sigue la orden del servo con constante τ
```

| De | Sale |
|---|---|
| `caida_libre` | Fricción: c (RPM/s) y b (1/s) |
| `escalones` y `freno_maximo` | Desaceleración agregada y τ por ensayo; contra el ángulo, la ganancia k y el **ángulo de contacto** (zona muerta) |
| `validacion` | Predicción con el modelo final y su RMSE |
| Todo | Planta para el PID con u ∈ [0, 1]: `G(s) = -Ku / ((s + b)(τ s + 1))`; polos y cero discretos con Ts (ZOH); rango de rampas alcanzables desde cada velocidad |

Resultados en `datos/identificacion/modelo/`: `modelo.json`, `escalones.csv`, `validacion.csv`,
`planta.png`, `validacion.png` y `polos_ceros.png`.

El máximo del modelo se obtiene de los ángulos efectivamente ensayados (159° con este plan),
en vez de extrapolar al máximo nominal de 180°. Para calcular las rampas usa la mediana de
las RPM iniciales registradas en `indice.csv` para cada nivel. Esto admite porcentajes decimales
y también campañas iniciadas con `--alto/--bajo`, sin depender de las claves JSON del barrido.

## Qué entregar

La carpeta completa `datos/identificacion/` (con `modelo/`), una nota con cualquier cosa rara (la
goma se movió, la fuente se apagó, un ensayo repetido) y un commit propio (`datos: identificacion`).
Si un ensayo queda `completo = no`, el índice dice el motivo; volver a correr la campaña lo repite.
