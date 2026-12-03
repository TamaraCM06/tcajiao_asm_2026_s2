# 4. Ensayos y modelo de la planta

Ensayos de lazo abierto para identificar la planta (§2.2 y §2.3 del enunciado) y el modelo que sale
de ellos, con dos comandos: `banco.py pid` en el banco y `banco.py modelo` en la computadora con
MATLAB. Instalación y flasheo: [ejecución, capturas y gráficas](03_ejecucion.md).

## Antes de empezar

- Firmware actual flasheado (`python banco.py flashear`).
- ENA del L298N sin jumper, servo con su fuente de 5 V, todos los GND unidos ([conexiones](01_conexiones.md)).
- Verificar fijación y protección del disco antes de la prueba; la pastilla debe quedar sin rozar
  en la posición liberada (comprobar con el motor desconectado). El estado documentado de las
  protecciones físicas está en [montaje](01_conexiones.md#protecciones-documentadas-y-límites).
- Ninguna otra consola o monitor abierto en el puerto.

## 1. Campaña: `python banco.py pid`

El disco empieza a moverse por sí solo a 18,5 % de motor. Para la campaña se usa 20–40 %,
porque se observaron medidas irregulares a 42,5 %. La pastilla de esponja empieza a tocar a 133° y 159°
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
   cumplir **los mismos valores de banda, conteo y cadencia que el ENSAYO del firmware**: 5 lecturas dentro de ±7 %
   de una referencia, una cada 500 ms (los valores se leen del CONFIG de la placa). Muestra la meseta
   de cada porcentaje; si alguno no se estabiliza antes del límite de impulso, lo marca.
   El barrido consulta `STATUS` desde la PC; el ENSAYO además exige un pulso aceptado nuevo.
   Comparten los parámetros, pero no son detectores idénticos ni garantizan igual decisión temporal.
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

## 2. Modelo de la planta: `python banco.py modelo`

`python banco.py modelo --nombre identificacion_acrilico_20_40` corre `herramientas/modelo_planta.m`
(MATLAB sin interfaz o GNU Octave, solo funciones base), que llama a `identificar_csv.m` y escribe
en `datos/<campaña>/modelo/`: `modelo.json`, `escalones.csv`, `friccion.csv`, `validacion.csv`,
`validacion_curvas.csv`, `perfiles_tau.csv` y las figuras. La versión anterior del modelo se copia a
`modelos_anteriores/<fecha>/` antes de regenerarlo. Los valores entre corchetes son macros de
`articulo/generado/valores.tex`, calculadas por `articulo/generar.py` desde estos archivos.

### 2.1 Ecuaciones

```text
dω/dt = −c − b·ω − a                (fricción del eje + freno, en RPM/s)
τ_n · da/dt + a = D(θ)              (respuesta del freno; τ_n por nivel de velocidad)
D(θ) = 0 para θ < θ_contacto;  D monótona no decreciente por tramos en [θ_contacto, θ_max]
```

| Símbolo | Significado | Valor |
|---|---|---|
| ω | velocidad del disco | RPM (el PID trabaja en rad/s) |
| c | fricción de Coulomb por unidad de inercia | 85,5 RPM/s [fricC] |
| b | fricción viscosa por unidad de inercia | 0,0906 s⁻¹ [fricB] |
| a | desaceleración que aporta la zapata | RPM/s |
| D(θ) | mapa estático ángulo → desaceleración | 159 RPM/s a 133° … 3043 RPM/s a 159° [Tabla III] |
| θ_contacto | primer ángulo con efecto | 133° [contacto]; liberado 90° |
| τ_alto, τ_bajo | tiempo efectivo de respuesta | 35,6 ms (banda 0-81 ms) [tauAlto]; 420 ms (366-553 ms) [tauBajo] |

### 2.2 Justificación física, término a término

1. **Ecuación de movimiento.** Con el motor en marcha libre (L298N con ENA en bajo), Newton
   rotacional dividido entre la inercia J da `dω/dt = −τ_r/J − τ_f/J`. Todo se expresa en
   desaceleraciones: sin sensor de par no se separa J de los pares, y el controlador ordena
   desaceleraciones. Con la masa y el radio del disco, `J = ½·m·R²` permitiría expresar pares
   (dato pendiente del grupo).
2. **Fricción del eje: Coulomb + viscosa.** De las 6 caídas libres se estima la pendiente local cada
   100 ms con una recta de ±100 ms (471 pares ω, dω/dt [fricN]) y se ajusta `r = c + b·ω` por
   mínimos cuadrados con c, b ≥ 0 (entre el ajuste completo, solo c y solo b, el de menor error que
   cumpla la restricción). El residuo punto a punto es grande (489 RPM/s [fricResStd]) porque derivar
   una medición cuantizada amplifica el ruido; por eso se valida la trayectoria integrada,
   `ω(t) = (ω0 + c/b)·e^(−bt) − c/b`, que predice el tiempo de cada caída libre hasta su última
   lectura válida con error medio de 4,9 % y máximo de 7,7 % [caidaTErrMedio, caidaTErrMax]. En el
   nivel alto el término viscoso es el 69 % de la fricción [fricViscAlto]; en el bajo domina Coulomb.
   No se modelan la fricción estática ni el efecto Stribeck: en caída libre la última lectura está
   entre 80 y 106 RPM [caidaUltimaMin/Max] aunque el sensor podría medir hasta 30 RPM
   (timeout de 100 ms, 20 ranuras) [rpmMinSensor].
3. **Freno, mapa estático.** La zapata ejerce fricción seca `τ_f = μ·N(θ)·r_z`. N = 0 hasta que la
   pastilla toca: zona muerta de 43° desde el liberado [servoGradosContacto]. La fricción seca no depende
   de la velocidad, así que `D` depende solo de θ: un mismo D ajusta ambos niveles y la validación
   tiene errores relativos parecidos en los dos (7-11 %). La pendiente de D crece de 43 a 147 RPM/s
   por grado [pendIni, pendFin], compatible con una relación fuerza–compresión no lineal de la
   pastilla, sin medición directa de fuerza; una recta se aleja hasta
   249 RPM/s (24 %) a 145° [linDesvMax, linDesvRel, linDesvAng]. Por eso D es una tabla monótona por
   tramos y no una ganancia.
4. **Freno, dinámica.** El primer orden agrupa el viaje del servo (hoja de datos MG90S: 0,1 s/60° sin
   carga → 72 ms hasta el contacto y 115 ms hasta 159° [servoViajeContacto, servoViajeMax]), la
   compresión de la esponja y la ventana del estimador (una vuelta: 29 ms en el nivel alto, 91 ms en el
   bajo [vueltaAlto, vueltaBajo]). τ_alto no queda resuelto (banda < 5·Ts) y es compatible con el
   viaje del servo; τ_bajo = 420 ms no se explica con esos efectos (suman ≤ ~200 ms) y los datos no
   permiten atribuir el resto.

### 2.3 Ajuste

- Datos: 22 frenados de ajuste (`escalones`, `freno_maximo`) a ángulo fijo, 4 de validación
  (`validacion`) que no intervienen en el ajuste, 6 caídas libres. Solo ensayos completos del índice.
- Cada frenado se recorta desde el cambio de ángulo; la escala de ruido de cada captura es
  `max(1,4826·MAD de la velocidad previa al freno, 3 % de ω0)`.
- Las ecuaciones con escalón de ángulo tienen solución cerrada. Para cada candidato de τ_n (0 y 60
  valores logarítmicos entre Ts/10 y el horizonte observado, 6,52 s) se estima D por ángulo con
  mínimos cuadrados con pesos de Huber (4 iteraciones) y regresión isótona (D no decrece con θ). τ_alto
  y τ_bajo se eligen por descenso por coordenadas (4 vueltas) minimizando el costo robusto.
- Banda de sensibilidad: valores de τ cuyo costo queda dentro del 5 % del mínimo. No es un intervalo
  de confianza.

### 2.4 Validación

Sobre los 4 ensayos de validación: RMSE medio 110,3 RPM, 9,0 % de la velocidad inicial
[valRmse, valRmseRel]; diferencia de tiempo de parada hasta 0,16 s [valDifParadaMax]. El modelo sigue
la pendiente media pero no el final: la última lectura válida está entre 193 y 278 RPM y la siguiente
es cero [valUltimaMin/Max], porque a esa velocidad la ventana del estimador (~250 ms) dura lo mismo
que la detención.

### 2.5 Modelo lineal para el control

El controlador ordena `u = a_pedida/Dmax ∈ [0, 1]` y la convierte con la inversa del mapa,
`θ = D⁻¹(u·Dmax)`. La no linealidad estática se cancela:

```text
dω/dt = −c − b·ω − a,   τ·da/dt + a = Dmax·u     →     G(s) = Δω/Δu = −Dmax / ((s + b)(τ·s + 1))
```

- Dmax = 3043 RPM/s = 318,7 rad/s² [kuRpm, kuRad]; τ nominal = 228 ms (media de niveles) [tauMedio].
- Polos s = −0,0906 y −4,389 s⁻¹; con ZOH y Ts = 20 ms, polos z = 0,9982 y 0,9160 y cero z = −0,9706.
- c es una perturbación constante conocida: la compensa la anticipación del controlador.
- Validez: (i) u entre 5,2 % [uContacto] y 1 (zona muerta debajo, prensado arriba); (ii) 250 a
  2100 RPM; (iii) disco girando; (iv) τ fijo, cuando cambia un orden de magnitud con la velocidad
  (motiva el control por regiones, [control PID](05_control.md) §5.7).

### 2.6 Periodo de muestreo

Ts = 20 ms: (1) coincide con la trama del servo; (2) llegan 14 pulsos por periodo en el nivel alto y
4,4 en el bajo [pulsosTsAlto, pulsosTsBajo]; (3) τ_bajo son 21 periodos y ωs es 528 veces la ωc de
diseño [muestrasTauBajo, razonMuestreo], muy por encima de la regla de 10-40. τ_alto (1,8 periodos)
no es observable a este Ts.

## Qué entregar

La carpeta completa `datos/<campaña>/` (con `modelo/`), una nota con cualquier cosa rara (la pastilla se
movió, la fuente se apagó, un ensayo repetido) y un commit propio (`datos: <campaña>`). Si un ensayo
queda `completo = no`, el índice dice el motivo; volver a correr la campaña lo repite.
