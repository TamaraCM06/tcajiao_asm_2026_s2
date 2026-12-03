# 5. Control PID

Cómo funciona el lazo cerrado, de dónde salen sus ganancias, cómo se corre y qué campañas existen.
El modelo que usa está en [ensayos y modelo](04_modelo.md) §2. Los valores entre
corchetes son macros de `articulo/generado/valores.tex` (las calcula `articulo/generar.py` desde
`datos/`); si la campaña cambia, cambian los valores, no las reglas.

## 5.1. Ley de control

El motor solo acelera el disco: el PID **mueve el freno**. Tras cortar el motor se esperan 300 ms;
la velocidad medida en ese instante, ω0, inicia la referencia.

```text
ω_ref(t) = max(0, ω0 − α·t)                        α = --rampa (RPM/s)
e        = ω − ω_ref                                 (rad/s; e > 0 pide más freno)
u_ff     = sat[0,1]((α − c − b·ω) / Dmax)           anticipación de la pendiente y la fricción
u[k]     = sat[0,1](u_ff + Kp·e[k] + I[k−1] + d[k])
I[k]     = I[k−1] + Ki·Ts·e[k]                       Euler hacia adelante; no se actualiza si u está
                                                     saturada y e empuja hacia ese límite (anti-windup)
d[k]     = Tf/(Tf+Ts)·d[k−1] + Kd/(Tf+Ts)·(ω[k]−ω[k−1])   Euler hacia atrás, sobre la medición
θ        = D⁻¹(u·Dmax)                               u = 0 libera a 90°; u menor que el contacto usa
                                                     el primer ángulo activo (133°)
```

- La rampa es alcanzable si `c + b·ω0 ≤ α ≤ c + Dmax`; si no, el firmware termina con
  `pid_rampa_no_alcanzable`.
- Dmax es la desaceleración de la curva en `--max-freno` (155° por omisión).
- Implementación: `firmware/src/pid_controller.c` (`pid_paso_con_base`) y
  `firmware/src/aplicacion.c` (`controlar_pid`). Configuración desde la PC:
  `herramientas/control_pid.py` (`preparar`).

## 5.2. Ganancias y su justificación

| Elemento | Regla | Por qué |
|---|---|---|
| Ki | Ki = Kp·b | El cero del PI, z_c = 1 − b·Ts = 0,9982 [clCeroPI], aproxima la cancelación del polo de fricción −b |
| Kp | Kp·Dmax = ωc = 1/(4·τ_d), τ_d = max(τ_alto, τ_bajo, Ts) = 420 ms | En el lazo auxiliar planta–PI, L(s) = ωc/(s(τs+1)) y ζ = 1/(2√(τ·ωc)) = **1** en τ = τ_d: sin oscilación |
| Kd | 0 | El ruido relativo de la medición es 6,3 % [ruidoRel]; su diferencia entre muestras equivale a 2,7·Dmax [ruidoDerivRel] |
| Tf | max(Ts, τ_d/2) = 210 ms | Filtro del derivativo cuando Kd > 0 |

- Con 155° (Dmax = 2453 RPM/s): Kp0 = 2,316·10⁻³, Ki0 = 0,210·10⁻³ (u por rad/s).
- Donde τ_n es menor, el mismo diseño queda sobreamortiguado (ζ = 1,36 con τ nominal, 3,4 con
  τ_alto): robusto pero lento. Lazo cerrado nominal: polos z = 0,9982 (cancela z_c), 0,9858 y
  0,9297; dominante τ = 1,40 s [clTauDom].
- Sin anticipación, un lazo de tipo 1 seguiría una rampa de 600 RPM/s con 1008 RPM de error
  [errRampaSinFF].
- Controlador: polo en z = 1 (integrador), cero en z_c; con Kd > 0, polo del filtro en z = Tf/(Tf+Ts).

El amortiguamiento y los polos anteriores corresponden al lazo auxiliar planta–PI sin la
dependencia de la anticipación respecto a la medición. Al linealizar también `u_ff(ω)`, el
proporcional efectivo de la ecuación característica es `Kp − b/Dmax`, con Dmax en rad/s².
Para el PI final de este lote (BASE), el modelo nominal con ZOH y Euler integral da polos
z = 0,9987; 0,9781; 0,9367, dentro del círculo unidad. Se calculan en
`articulo/generar.py:polos_pi_con_anticipacion` y se contrastan contra una representación de estado
independiente en las pruebas. Es estabilidad local del modelo, no una garantía con saturación,
ruido o disco detenido.

## 5.3. Consigna, registro y seguridad

- **Consigna**: la define el operador con `banco.py control` (`--motor` velocidad inicial, `--rampa`
  pendiente, `--max-freno` ángulo máximo). La placa valida cada parámetro.
- **Registro**: PID deja CSV, JSON, PNG y `.serial.txt`; lazo abierto conserva CSV, JSON y PNG,
  sin registro serial completo en la implementación actual. Rutas de lote en §5.8.
- **Seguridad**: `banco.py control` acepta motor hasta 40 % (máximo de la identificación) y ángulo
  hasta el máximo ensayado del modelo (159°), también con la perturbación sumada. El firmware limita el impulso del motor a 60 s, lo corta
  antes de frenar, libera el freno ante plazo perdido, fallo del actuador o falta de pulsos, y `STOP`
  (Ctrl+C) detiene todo.

## 5.4. Cómo ejecutarlo

Desde `proyecto_2_grupal`. Sin `-p` se detecta una placa USB-serie única.

```powershell
python banco.py modelo --nombre identificacion_acrilico_20_40                       # regenerar el modelo
python banco.py control --nombre identificacion_acrilico_20_40 --simular            # sin hardware
python banco.py flashear -p COM12
python banco.py control --nombre identificacion_acrilico_20_40 -p COM12 --motor 35 --rampa 600 --periodo 20
```

El programa pide Enter antes del arranque. Acelera hasta el criterio de estabilidad, corta el motor,
registra 300 ms de caída libre, toma ω0 y aplica la rampa. La placa libera el freno sin pulsos y, tras
un segundo continuo en cero, cierra el ensayo y se imprimen las métricas de §5.6. `--kp`, `--ki`,
`--kd` reemplazan las ganancias de §5.2; `--etiqueta texto` se agrega al nombre de la captura;
`--sin-abrir-grafica` guarda el PNG sin abrir el visor. La simulación usa la curva completa, τ
interpolado y las mismas mejoras que el firmware; no acredita la estabilidad del montaje físico.

## 5.5. Campañas

Con `--lote`, solo se cuentan capturas de ese lote; sin él, se consulta el histórico.
Solo cuentan capturas completas, con CSV presente, filas ordenadas, mismo modelo y mismo perfil.
Las simulaciones y los intentos fallidos no cuentan. Toda campaña se reanuda con el mismo comando.

### Sintonía (enunciado §2.5)

Un término a la vez, motor 35 %, rampa 600 RPM/s, Ts 20 ms, máximo 155°, anticipación y filtro fijos.

| Paso | Variantes | Comando |
|---|---|---|
| Kp | Kp0 y 1,5·Kp0 (con Ki0, Kd = 0) | `control` con `--kp` |
| Ki | Kp = 1,5·Kp0 y Ki en 0 (`I0`), Ki0 (`BASE`) y 4·Ki0 (`I4`) | `control --estudio` |
| Kd | Kp = 1,5·Kp0, Ki0 y Kd en 10⁻⁴ (`D1`, T_d ≈ 29 ms) y 3·10⁻⁴ (`D3`, T_d ≈ 86 ms) | `control --estudio` |

- Ti = Kp/Ki ≈ 16,5 s con Ki0 es largo frente a un frenado de segundos; 4·Ki0 lo baja a 4,1 s.
  Con 600 RPM/s, D1 y D3 aportan unas −0,006 y −0,019 unidades de acción frente a ~0,15 observadas.
- El estudio histórico usó dos capturas por variante. Las sesiones nuevas usan tres, con orden
  alternado entre pasadas (`--repeticiones 3`, por omisión). Separarlas con `--lote`; procedimiento
  y conservación en [ejecución §3.8](03_ejecucion.md#38-organización-por-lote-y-conservación-de-evidencia).
- Criterio: menor IAE con saturación < 20 % y como mucho dos cruces de la referencia (§5.6); no se
  elige por un solo RMSE ni se combinan Ki y Kd sin validar la combinación. Kd = 0 sigue siendo
  válido si los datos lo respaldan.
- Las ganancias elegidas se guardan en `datos/<campaña>/control/sintonia.json` (formato de ejemplo abajo), que usa la
  comparación final. Con `--lote`, la ruta es `control/lotes/<lote>/sintonia.json`; no se toma
  silenciosamente la elección de otro lote:

  ```json
  {"ganancias_finales": {"kp": 0.00347449, "ki": 0.000839756, "kd": 0}, "criterio": "menor IAE, sin saturar"}
  ```

```powershell
python banco.py control --nombre identificacion_acrilico_20_40 --estudio --listar   # cobertura
python banco.py control --nombre identificacion_acrilico_20_40 -p COM12 --estudio
```

### Observación del lote `entrega_20261202` (2 de diciembre)

Se completaron tres capturas por variante, conservando todas. Los registros no presentan
muestras perdidas ni líneas seriales inválidas. Persisten oscilaciones de la velocidad medida,
entre 16 y 100 pulsos rechazados por captura y diferencias de RPM al comenzar la rampa
(1453–2172 RPM entre las quince capturas). Por ello, las medias describen este lote y no
establecen superioridad estadística ni separan por completo ganancias y condiciones iniciales.
Tres capturas contienen lecturas NaN posteriores al tramo evaluado; no se rellenaron.

Se aplicaron los filtros de saturación y cruces a **cada repetición**, antes de comparar el IAE
medio. BASE cumple en las tres (un cruce en cada una, saturación máxima 1,24 %) y tiene el menor
IAE medio entre las variantes admisibles: 253 ± 52 RPM·s, frente a 294 ± 34 de I0 y 297 ± 32 de I4.
D1 obtiene 227 ± 75 RPM·s, pero una captura tiene tres cruces; D3 también supera ese límite en
una repetición. Se eligió BASE (Kp = 0,00347449, Ki = 0,000209939, Kd = 0) para la comparación
final, sin combinar términos de variantes distintas. Esto justifica conservar el integral base
y no añadir derivativo para esa comparación; todavía no demuestra mejora frente a lazo abierto.

La evidencia y sus hashes se guardan en `control/lotes/entrega_20261202/sintonia.json`; las tablas
se reproducen seleccionando ese lote en el generador del artículo. Las capturas elegidas de BASE
comienzan la rampa entre 1880 y 1977 RPM; las condiciones iniciales de la comparación final deben
revisarse también a partir de las RPM medidas, no solo del porcentaje PWM.

### Casos A-F (sensibilidad del PID)

| Caso | Motor | Rampa | Ts | Para qué |
|---|---|---|---|---|
| A | 35 % | 600 RPM/s | 20 ms | Referencia |
| B, C | 35 % | 450, 900 | 20 ms | Pendiente de la rampa |
| D, E | 30 %, 25 % | 600 | 20 ms | Velocidad inicial |
| F | 35 % | 600 | 40 ms | Periodo de muestreo (mejora §5.7) |

```powershell
python banco.py control --nombre identificacion_acrilico_20_40 --listar
python banco.py control --nombre identificacion_acrilico_20_40 -p COM12 --pendientes
```

### Comparación final (enunciado §2.6)

Lazo abierto con ángulo fijo frente a PID, mismas condiciones iniciales, 3 repeticiones por condición
y dos velocidades: motor 35 % (caso A) y 25 % (caso E), rampa 600 RPM/s, ganancias finales.

- Ángulo del lazo abierto: el que cumple D(θ) = α − c − b·ω0/2 con ω0 la meseta del motor (137,4° a
  35 %, 137,8° a 25 % [laAnguloAlto, laAnguloBajo]). Un ensayo suelto se corre con `--lazo-abierto`
  (sin valor usa ese ángulo; con valor, el indicado) y usa `ENSAYO`.
- En ambos casos la referencia parte de la velocidad medida al frenar; al lazo abierto se le calcula
  el error contra esa misma rampa.
- La campaña alterna PID y lazo abierto en cada ronda para no mezclar la deriva del montaje con la
  condición; cuenta las capturas de los casos A y E que ya existen con las mismas ganancias.

```powershell
python banco.py control --nombre identificacion_acrilico_20_40 --final --listar   # cobertura
python banco.py control --nombre identificacion_acrilico_20_40 -p COM12 --final   # usa sintonia.json
```
- Frenar antes no prueba un mejor control: el mínimo tiempo es el freno al máximo, que equivale a
  bloquear la rueda. Se compara seguimiento y repetibilidad.

### Observación de la comparación final del lote `entrega_20261202`

Las cuatro condiciones tienen tres capturas completas. Las tres PID al 35 % se reutilizan de
BASE, por lo que no quedaron alternadas con los LA; las otras condiciones se capturaron después.
Las medias y desviaciones están en `articulo/generado/resultados.md`, seleccionando este lote.
Al 35 %, IAE PID = 253 ± 52 frente a LA = 258 ± 37 RPM·s; el RMSE PID es mayor
(110,7 frente a 105,2 RPM). Al 25 %, IAE PID = 92 ± 31 frente a LA = 150 ± 54 RPM·s, y RMSE
60,9 frente a 99,6 RPM. No hay una mejora uniforme en las dos velocidades.
La variabilidad del tiempo de frenado baja con PID al 35 %, pero sube al 25 %.

Las RPM iniciales son PID 1936 ± 50 y LA 1944 ± 115 al 35 %; PID 1149 ± 145 y LA 1075 ± 83
al 25 %. No se estableció previamente una tolerancia entre condiciones, de modo que no se puede
afirmar equivalencia estricta ni superioridad estadística. Se conservan todos los ensayos; la
tabla no convierte las diferencias de preparación en efectos causales del controlador.

Los LA cierran con `STOP`, enviado por la PC tras un segundo continuo de velocidad cero;
esto es el cierre automático previsto para `ENSAYO`, no una captura interrumpida.
No hay vencimientos perdidos ni datos ausentes en los tramos evaluados. Los tiempos de muestra
LA varían aproximadamente entre 19,53 y 20,47 ms, frente a 19,99–20,43 ms en los PID del lote.
Las columnas de referencia, error y saturación no se transmiten en LA: referencia y error se
reconstruyen contra la rampa, y saturación queda no disponible, no se supone cero.

Como comprobación adicional de identificación semiautomática se predijo el LA al 35 % terminado
en `3b0bba8f`, no usado para ajustar el modelo: RMSE de 123,7 RPM (6,8 % de su velocidad inicial),
parada medida a 3,30 s y predicha a 3,08 s desde el freno. Es una validación nueva en PC sobre una
captura física existente; no es otro ensayo ni demuestra por sí sola validez global del modelo.

## 5.6. Métricas

Tramo evaluado: desde el inicio del frenado (PID: primera muestra con u > 0; lazo abierto: primer
cambio de ángulo) hasta la primera lectura nula o el fin de la rampa.

| Métrica | Definición |
|---|---|
| IAE, RMSE, sesgo, error máximo | Σ\|e\|Δt; √(media e²); media de e (negativo = frena de más); max\|e\| |
| Tiempo de frenado | Del inicio del frenado a la primera lectura nula |
| Cruces | Cambios de signo de e entre muestras con \|e\| > 2·σ_rel·ω_ref |
| Saturación | % de muestras con `saturado = 1` |
| Variabilidad | Desviación estándar entre repeticiones de IAE y tiempo de frenado |
| Recuperación (perturbación) | Error máximo tras la perturbación y tiempo desde ella hasta que \|e − e_previo\| vuelve a la banda de 2·σ_rel·ω_ref durante 5 muestras, contado después de que el error salió de esa banda (e_previo = media de los 0,5 s previos) |
| Antibloqueo | Activaciones, desaceleración máxima estimada con 5 muestras y última lectura válida |

Las calcula `herramientas/metricas_control.py`; `control_pid.py` imprime el resumen al terminar y lo
guarda en el JSON de la captura, y `articulo/generar.py` arma las tablas del artículo y
`articulo/generado/resultados.md` con todas las campañas (sintonía, A-F, comparación final y mejoras).

## 5.7. Mejoras (puntos extra)

Cada una se compara contra el PID con las ganancias finales, mismo motor y rampa, 3 repeticiones.

| Mejora | Cómo funciona | Cómo se corre |
|---|---|---|
| Identificación semiautomática | `banco.py pid` (barrido y plan sin intervención) + `banco.py modelo` (ajuste y validación separada) + `banco.py predecir` (predice un ensayo de lazo abierto nuevo con la misma ecuación del ajuste; da RMSE y paradas y deja `<captura>_prediccion.png/.json`) | `python banco.py predecir --archivo datos/<captura>.csv` |
| Periodos de muestreo | Campaña `--muestreo`: 20 y 40 ms, tres capturas nuevas por periodo, ganancias finales congeladas en un plan y orden alternado. Se comparan ganancias finales iguales; Ts cambia la actualización del control, el número de tramas del servo por orden y la detección de plazo a 2·Ts | `--muestreo --lote muestreo_20261202 --ganancias-de entrega_20261202` |
| Regiones de operación | Dos juegos de ganancias por velocidad: por encima de 1380 RPM [regUmbral] se diseña con τ = 81 ms [regTau] (Kp 5,2 veces mayor [regFactor]); histéresis ±69 RPM; el integral se conserva al cambiar. Comando `PIDG <kp_alta> <ki_alta> <umbral_rpm>` | `--regiones` |
| Rechazo de perturbaciones | Desde 1,0 s después del inicio de la rampa, el firmware suma +2° al ángulo del PID sin avisarle (≈ +155 RPM/s de roce [pertDelta]); solo con u > 0. Con +5° el mínimo activo puede superar la desaceleración de la rampa y exigir liberaciones intermitentes del freno. Se mide el error máximo y el tiempo de recuperación (§5.6). Comando `PIDX <delta_deg> <inicio_ms>`. La simulación predice que con las ganancias de diseño el error crece ~130 RPM y no vuelve a la banda dentro del frenado: el integral (Ti ≈ 11-16 s) es lento frente a ~2 s; la recuperación depende de Ki (estudio I4) | `--perturbacion 2` |
| Antibloqueo simplificado | Si d̂ = (ω[k−5] − ω[k])/(5·Ts) supera c + b·ω + D(θ[k−1]) + 2,65·ω [abK], se libera el freno 143 ms [abLiberacion] sin ejecutar el PID (integral congelado) y luego se reanuda; necesita 6 lecturas válidas nuevas antes de volver a evaluar. No mide deslizamiento vehicular. Comando `PIDA <k_ab> <n> <t_lib_ms>`. Escenario: motor 25 %, rampa 2500 RPM/s, máximo 159°. En la simulación nominal ensayada no se activa; una activación en el banco indica desaceleración aparente por encima del umbral y puede deberse también a ruido o error del modelo, sin demostrar bloqueo físico | `--antibloqueo` |

### Comparación de periodos con ganancias finales

El extra §4.2 se ejecuta en un lote independiente. Son seis ensayos nuevos, con motor 35 %, rampa
600 RPM/s, máximo 155°, Kp = 0,00347449, Ki = 0,000209939 y Kd = 0. Solo cambia Ts:
20 ms (50 actualizaciones/s) frente a 40 ms (25/s). La trama PWM del servo sigue siendo de 20 ms,
y el timeout del sensor sigue siendo de 100 ms. El integrador aplica el Ts correspondiente sin
cambiar Ki; el filtro permanece en aproximadamente 210 ms. El plazo máximo admitido por el PID
es dos periodos: 40 y 80 ms respectivamente, un efecto derivado de cambiar Ts.

```bash
python banco.py control --muestreo --lote muestreo_20261202 --ganancias-de entrega_20261202 --listar
python banco.py control --muestreo --lote muestreo_20261202 --ganancias-de entrega_20261202
```

Los ensayos se ordenan TS20, TS40, TS40, TS20, TS20, TS40. Cada uno pide Enter y el comando se
puede reanudar. Se guardan en `control/lotes/muestreo_20261202/periodos/TS20/` y `TS40/`.
El archivo `plan_muestreo.json` conserva ganancias, modelo, repeticiones y hash de la sintonía de
origen; si esta cambia después, el lote conserva su configuración. Un modelo o número de
repeticiones diferente exige otro lote. `--listar` consulta sin crear capturas ni abrir la placa.
Las capturas de muestreo no se suman a la sintonía ni a la comparación final anteriores.

No se espera que 40 ms sea necesariamente mejor. Se comparan IAE, RMSE, tiempo de frenado,
cruces, saturación, variabilidad y Δt realmente observado. Las RPM iniciales deben revisarse para
no confundir su variación con el efecto del muestreo. Un error de plazo o captura incompleta se
investiga con JSON y registro serial antes de repetir o proponer cambios al firmware.

Para generar las tablas junto con la comparación final, seleccionando ambos lotes explícitamente:

```bash
MUESTREO=muestreo_20261202 articulo/compilar.sh
```

`articulo/lote.txt` sigue apuntando a `entrega_20261202` para la sintonía y la comparación final.
`MUESTREO` selecciona únicamente las filas del extra. El generador también acepta
`--lote-muestreo muestreo_20261202`. La lectura exige perfiles coincidentes y no mezcla periodos
con ganancias originales del modelo, simulaciones o mejoras activas.

### Resultado del lote `muestreo_20261202`

Se completaron tres repeticiones a 20 ms y tres a 40 ms, en el orden previsto. Los seis JSON
coinciden con el modelo y las ganancias congelados en `plan_muestreo.json`; se recalcularon las
métricas desde los CSV y coinciden con las guardadas. Todas las capturas cierran por
`disco_detenido`, sin pérdidas de muestras, líneas inválidas ni errores seriales.

| Medida (media ± desviación) | 20 ms | 40 ms |
|---|---|---|
| RPM al comenzar la rampa | 1973 ± 118 | 1961 ± 87 |
| IAE (RPM·s) | 248 ± 64 | 225 ± 24 |
| RMSE (RPM) | 103,5 ± 18,0 | 92,1 ± 8,5 |
| Tiempo de frenado (s) | 3,23 ± 0,28 | 3,20 ± 0,17 |
| Cruces fuera de banda | 1 en cada repetición | 1, 0, 1 |
| Saturación registrada (%) | 0,80 ± 0,70 | 0 en las tres |
| Δt observado (ms), extremos de los CSV | 19,986–20,384 | 39,994–40,372 |

En este lote, 40 ms reduce el IAE medio aproximadamente un 9,5 %, y también reduce el RMSE y
la dispersión observada de IAE y tiempo de frenado. Ambos periodos ejecutan y cierran sin
fallos de plazo. Las RPM medias son próximas, pero siguen variando entre capturas; con solo
tres repeticiones no se afirma superioridad estadística ni estabilidad global. El promedio de
20 ms está influido por su tercer ensayo (IAE 322 RPM·s), que comienza a 2105 RPM; no se elimina
ese ensayo. A 40 ms se registran la mitad de muestras, lo que limita la detección de
picos y saturaciones breves y debe considerarse al interpretar las diferencias.

La espera configurada de 300 ms se ejecuta en el primer instante de muestreo elegible: el
control empieza cerca de 0,302 s a 20 ms y 0,322 s a 40 ms. Ese desplazamiento de una muestra
es consecuencia del periodo, no una espera adicional configurada. Una captura de cada periodo
contiene NaN después del tramo evaluado (cinco muestras a 20 ms y dos a 40 ms); se conservan
sin interpolar y no alteran las métricas anteriores.

Con el modelo nominal y las ganancias finales, la linealización PI con anticipación da polos
z = 0,9987; 0,9781; 0,9367 a 20 ms, y 0,9974; 0,9559; 0,8794 a 40 ms. Ambos conjuntos están
dentro del círculo unidad; es una predicción local del modelo, compatible con que los seis
ensayos completaran el seguimiento. El tiempo de respuesta más lento identificado, 420 ms,
abarca aproximadamente 21 muestras a 20 ms y 10,5 a 40 ms. Son razones para que ambos periodos
sean candidatos viables, sin resolver la dinámica rápida del freno ni los efectos del ruido.

La comparación cubre el extra de implementar dos periodos y analizar su desempeño experimental,
sujeto a demostración y evaluación del profesor. No sustituye la comparación final previa a dos
velocidades: aquella sigue documentada a 20 ms. Adoptar 40 ms como configuración final para todo
el rango requeriría validarlo también a la otra velocidad.

### Inicio de la comparación por regiones

Se usa el lote `regiones_20261202`: tres ensayos nuevos con regiones frente a los tres TS20
recientes del lote `muestreo_20261202`. Los perfiles de esas referencias coinciden con las
condiciones nuevas: motor 35 %, rampa 600 RPM/s, Ts 20 ms, máximo 155°, Kp 0,00347449,
Ki 0,000209939 y Kd 0. Se mantiene 20 ms para estudiar solo el cambio de ganancias por velocidad.
Los hashes de las referencias, el modelo y la sintonía están en `plan_regiones.json`.
El plan es un registro de la comparación, no un ejecutor automático de tres capturas.

La región alta usa Kp ≈ 0,012004731 y Ki ≈ 0,001088042, calculados con el borde superior de la
banda del tiempo de respuesta alto. La región baja conserva las ganancias finales. El umbral
central es 1380,3 RPM: al inicio se elige alta por encima de él; luego se cambia a baja por debajo
de 1311,3 RPM y se vuelve a alta al alcanzar 1449,3 RPM. Esa histéresis evita cambiar de juego
por cada pequeña fluctuación alrededor del umbral. El integral se conserva; un cambio en la
acción proporcional al conmutar sigue siendo posible.

Ejecutar este comando una vez por ensayo (tres veces en total):

```bash
python banco.py control --lote regiones_20261202 --etiqueta reg --regiones --kp 0.00347449 --ki 0.000209939 --kd 0
```

Cada ejecución pide Enter y conserva CSV, JSON, PNG y serial en `mejoras/reg/`, con nombre único.
Revisar la primera captura antes de completar las otras dos. En el CSV `region=1` indica alta y
`region=0` baja; comprobar que efectivamente se usen ambas. Comparar IAE, RMSE, saturación,
cruces y variabilidad contra las referencias, junto con sus RPM iniciales. La reutilización de
TS20 evita nuevos controles, pero no alterna modos en el tiempo: declarar esa limitación.
Un error menor no se presupone. El firmware ya contiene esta lógica; no requiere reflasheo.

### Resultado de la comparación por regiones

Se verificaron los tres ensayos del lote `regiones_20261202` contra las tres referencias TS20
registradas en su plan, comprobando sus hashes y perfiles. Las seis capturas son completas y
sus métricas se reprodujeron desde los CSV. Las tres de regiones reciben ambos juegos de
ganancias y usan región alta y baja; no tienen pérdidas de muestras, datos ausentes ni errores
seriales. No se modifican las ganancias finales del PID fijo.

| Medida (media ± desviación, tres capturas) | Ganancias fijas | Por regiones |
|---|---|---|
| RPM iniciales | 1973 ± 118 | 2023 ± 173 |
| IAE (RPM·s) | 248 ± 64 | 268 ± 56 |
| RMSE (RPM) | 103,5 ± 18,0 | 102,2 ± 8,7 |
| Sesgo (RPM) | −5,0 ± 10,7 | 13,0 ± 2,7 |
| Tiempo de frenado (s) | 3,23 ± 0,28 | 3,38 ± 0,36 |
| Cruces por repetición | 1, 1, 1 | 1, 1, 3 |
| Saturación registrada (%) | 0,80 ± 0,70 | 7,08 ± 1,95 |

El IAE medio aumenta aproximadamente un 8,1 %; el RMSE baja solo un 1,3 %, dentro de la
variación observada. La dispersión del RMSE y del sesgo disminuye, pero no la del tiempo de
frenado. No hay una mejora uniforme que justifique sustituir el PI fijo por estos juegos de
ganancias. Una repetición alcanza tres cruces, por encima del criterio empleado para elegir las
ganancias finales; ese criterio no es un requisito literal del extra.

En las tres capturas se observan respectivamente cinco, tres y una conmutaciones durante el
tramo evaluado, todas coherentes con los umbrales de histéresis. Las 36 muestras saturadas
recortan hacia u = 0 (liberación), no hacia freno máximo; 35 ocurren en la región alta.
Con iguales RPM de error, la alta multiplica la corrección proporcional por aproximadamente
3,45 respecto al PI fijo, y acumula corrección integral más rápidamente. Por ello puede liberar
el freno ante caídas de velocidad medida que con ganancias bajas producirían una corrección
menor. El patrón es compatible con mayor sensibilidad a las fluctuaciones y conmutaciones, pero
no identifica por sí solo una causa física única ni demuestra inestabilidad matemática.

Las velocidades iniciales y el orden temporal también limitan la atribución causal: se reutilizan
referencias previas sin alternar ambos modos; además, los rechazos de pulsos en regiones son
60, 159 y 134 frente a 54, 56 y 45 en las referencias. El contador acredita que se rechazaron
flancos, no permite reconstruir cuál velocidad fue físicamente correcta ni atribuir el cambio
exclusivamente a las ganancias. Se conservan todos los ensayos.

El extra tiene demostración de dos juegos de ganancias, conmutación y comparación experimental,
aunque el resultado no favorezca estas ganancias por regiones. Su evaluación corresponde al
profesor. Para reproducir las tablas sin mezclar lotes ni perfiles:

```bash
MUESTREO=muestreo_20261202 REGIONES=regiones_20261202 articulo/compilar.sh
```

El generador usa `plan_regiones.json` para escoger las referencias y aceptar solo el modelo,
perfil y mejora previstos. Cambiar una referencia invalida su hash; otros perfiles no se suman
al promedio de este experimento.

### Inicio de la comparación con perturbación

El lote `perturbacion3_20261202` conserva tres referencias TS20 sin perturbación, identificadas
por ruta y hash en `plan_perturbacion.json`. Se harán tres capturas individuales nuevas con las
mismas ganancias fijas, motor 35 %, rampa 600 RPM/s, Ts 20 ms y máximo PID de 155°.
No se habilitan regiones ni antibloqueo en esta comparación.

Desde 1000 ms después del inicio de la rampa (aproximadamente 1,30 s desde el corte del motor),
el firmware añade +3° al ángulo calculado por el PID. La suma se hace después de la ley de
control: el PID observa el efecto a través de las RPM y no incorpora ese offset en su anticipación.
Permanece habilitada hasta el cierre, aplicada solo mientras la acción PID sea mayor que cero.
Si el PID libera, el offset deja de aplicarse; no es un escalón de par constante medido.
La orden total queda como máximo en 158°, dentro del máximo identificado de 159°.

Ejecutar una vez por ensayo, tres veces en total; revisar la primera captura antes de continuar:

```bash
python banco.py control --lote perturbacion3_20261202 --etiqueta pert3 --perturbacion 3 --perturbacion-inicio 1000 --kp 0.00347449 --ki 0.000209939 --kd 0
```

Se espera que el roce adicional tienda a dejar la velocidad por debajo de la referencia y que
el PID reduzca su acción para compensar. La respuesta puede ser parcial: el freno no devuelve
energía perdida. No se presupone un error ni un tiempo de recuperación concretos.
Comprobar en CSV `perturbacion_deg` que el offset realmente se aplicó, y en JSON los parámetros
efectivos recibidos por la placa. Las capturas quedan en `mejoras/pert3/` dentro del lote.

Además de IAE/RMSE y saturación, se registra el error máximo después de la perturbación y el
tiempo de recuperación definido en §5.6. Se toma el error medio de los 0,5 s anteriores y se
comprueba el regreso a su banda de ruido durante cinco muestras consecutivas, tras salir de ella.
`salio_de_banda=false` y recuperación 0 significan que no se detectó salida de la banda; `NaN`
significa que salió y no se observó recuperación dentro del tramo, no corrupción del registro.
Estos indicadores no equivalen necesariamente a volver a error cero. No se requiere intervención
manual sobre el disco ni reflasheo: la lógica PIDX ya está en el firmware.

### Reinicio del protocolo con +3°

Por solicitud expresa del grupo se eliminaron del árbol de trabajo los lotes de +2° y +5°,
incluidas sus capturas y planes, y se inicia un lote independiente de +3°. Esta selección
es una amplitud de ensayo acordada, no una sintonía óptima demostrada. No se trasladan
resultados de los lotes eliminados al nuevo protocolo ni se presupone una mejora.
Las tres capturas de +3° están completas y analizadas. Se mantiene el máximo PID de 155°:
con el offset, la orden total máxima es 158°, dentro del rango identificado.

El tiempo de recuperación registra el primer retorno a la banda durante cinco muestras;
no exige permanecer dentro de ella hasta el final. Revisar también el tramo posterior
para distinguir un retorno transitorio de una recuperación sostenida.

### Resultado de las tres perturbaciones +3°

El lote `perturbacion3_20261202` contiene tres capturas completas, sin pérdidas ni NaN
dentro del intervalo evaluado. Se verificaron parámetros contra el plan, filas CSV contra
el serial y hashes de las referencias. Los ensayos 2 y 3 contienen cinco lecturas RPM NaN
cada uno después del primer cero; se conservan y no entran en las métricas de seguimiento.

| Condición (n = 3) | RPM inicial | IAE (RPM·s) | RMSE (RPM) | Sesgo (RPM) |
|---|---:|---:|---:|---:|
| Referencias sin perturbación | 1973 ± 118 | 248,0 ± 64,4 | 103,5 ± 18,0 | −5,0 ± 10,7 |
| Perturbación +3° | 1911 ± 97 | 366,9 ± 21,9 | 159,1 ± 18,3 | −122,9 ± 16,1 |

Valores: media ± desviación estándar muestral. La comparación es descriptiva: se reutilizan
referencias anteriores, sin alternar condiciones, y difieren las RPM iniciales. El offset se
aplicó correctamente desde unos 1,302 s. El PID redujo su orden, pero no llegó a liberar
completamente dentro del tramo posterior evaluado: el offset siguió activo. Se observa
compensación parcial y exceso de frenado, no rechazo sostenido. Saturación PID = 0 % en
las tres capturas; esto no implica ausencia de roce adicional.

Los tiempos de primer retorno a banda son 0,42 / 0,14 / 0,48 s; después vuelve a salir en
los tres casos. No deben presentarse como recuperación sostenida. El primer cero aparece
con referencias todavía de 330,2 / 130,5 / 269,1 RPM. El tiempo al primer cero desde la
rampa baja de 3,23 ± 0,28 s a 2,78 ± 0,28 s; aquí no demuestra mejor seguimiento.
Los registros permiten evaluar el extra de perturbación reproducible, sin afirmar rechazo
satisfactorio ni diagnosticar un fallo de firmware. Véase el [informe por ensayo](../datos/identificacion_acrilico_20_40/control/lotes/perturbacion3_20261202/resultados.md).

### Nueva repetición con +2°

Después de revisar las tres capturas de +3°, el grupo solicita repetir +2° en un lote
independiente `perturbacion2_repeticion_20261202`. Se conservan las capturas y el análisis
de +3°. El nuevo plan mantiene modelo, ganancias, motor 35 %, rampa 600 RPM/s, Ts 20 ms,
máximo PID 155° e inicio a 1000 ms desde la rampa; cambia únicamente el offset a +2°
(máximo total 157°). Tres ejecuciones individuales, revisar la primera antes de continuar.
Las tres referencias sin perturbación siguen identificadas por ruta y SHA256 en el plan.
El lote ya contiene tres capturas completas y analizadas. La selección de amplitud
es posterior a la observación de +3° y debe declararse al comparar ambos lotes.

```bash
python banco.py control --lote perturbacion2_repeticion_20261202 --etiqueta pert2 --perturbacion 2 --perturbacion-inicio 1000 --kp 0.00347449 --ki 0.000209939 --kd 0
```

### Resultado de la nueva repetición +2°

Las tres capturas tienen 197, 208 y 182 muestras completas, sin NaN, líneas inválidas ni
vencimientos perdidos; CSV contrastados con sus seriales. Perfiles y offset coinciden con
el plan. Media ± desviación estándar: RPM inicial 1805 ± 135, IAE 311,4 ± 51,8 RPM·s,
RMSE 143,0 ± 10,2 RPM y sesgo −105,1 ± 7,6 RPM. El tiempo al primer cero desde la rampa
es 2,58 ± 0,26 s. Las referencias sin perturbación tienen IAE 248,0 ± 64,4 RPM·s y
RMSE 103,5 ± 18,0 RPM; el lote +3°, 366,9 ± 21,9 RPM·s y 159,1 ± 18,3 RPM.
La comparación es descriptiva: difieren RPM iniciales, orden temporal y amplitud; no se
seleccionan ganancias nuevas ni se afirma superioridad estadística de +2°.

Los retornos a banda de error previo son 0,28 / 0,04 / 0,12 s; después hay 42 / 2 / 34
muestras fuera. El segundo ensayo permanece el 95,6 % del tramo posterior dentro de esa
banda, pero su error previo era −118,1 RPM. Recuperar ese nivel no equivale a seguir la
referencia; tras dos salidas a 2,662 y 2,682 s vuelve a la banda hasta el fin evaluado.
Los otros dos mantienen desviación al final. No se demuestra recuperación robusta del
seguimiento en las tres repeticiones.

La orden normalizada permanece positiva después del escalón: sigue aplicado el offset.
Su promedio total baja en los ensayos 1 y 3 y sube en el 2; no se debe confundir el total
con la contribución correctora del PI, pues la anticipación aumenta al bajar las RPM.
El primer cero aparece con referencias aún de 232,0 / 248,9 / 291,3 RPM. El máximo error
global de la primera captura ocurrió antes del offset y no puede atribuirse a este.
[Informe completo y comparación con +3°](../datos/identificacion_acrilico_20_40/control/lotes/perturbacion2_repeticion_20261202/resultados.md).

La síntesis de ambas amplitudes está incorporada en la sección VII, el abstract y las
conclusiones del artículo. `articulo/perturbaciones.txt` conserva la selección de lotes para
regenerar cifras y detalles en `articulo/generado/resultados.md`. El artículo compilado
mantiene cuatro páginas incluidas las referencias; el contexto azul sigue a cargo del grupo.

### Protocolo de antibloqueo simplificado

Se prepara `antibloqueo_20261202`, con perfil, hashes y orden de ejecución en
`plan_antibloqueo.json`. Tres ensayos activados (`ab`) y tres desactivados (`ab_no`), en orden
`ab, ab_no, ab_no, ab, ab, ab_no`; revisar el primero antes de continuar. Cada comando hace
un solo ensayo, no ejecuta las seis capturas automáticamente. Los ensayos activados quedan en
`mejoras/ab/`; los desactivados, en `individuales/ab_no/`. No reutilizar como controles los
lotes anteriores: cambian rampa, máximo y normalización de la curva.

Se mantienen Kp = 0,00347449, Ki = 0,000209939 y Kd = 0, con motor al 25 %, Ts = 20 ms,
rampa 2500 RPM/s y máximo 159°. El escenario exigente ya estaba previsto en esta guía;
no garantiza activaciones. No se añaden regiones, perturbación ni intervención manual.

El detector `antibloqueo_libera` de `firmware/src/aplicacion.c` estima la desaceleración con
seis lecturas válidas separadas por cinco intervalos (unos 100 ms). Compara esa caída con
`c + b*omega + D(angulo_anterior) + k*omega`, donde k = 2,65309356 s⁻¹ procede de
`3*sqrt(2)*sigma_rel/(5*Ts)`. Es un margen derivado del ruido, no un detector de deslizamiento
ni una garantía probabilística. La orden anterior y el modelo son aproximaciones: un exceso
puede ser físico o de medición.

Si supera el límite, libera a 90°, fija u = 0 y congela la integración durante 143,333 ms,
calculados como dos viajes nominales sin carga entre 90° y 133°. Al muestrear a 20 ms,
la reanudación puede observarse unos 160 ms después; no es una medida de posición del servo.
Después exige seis lecturas nuevas antes de evaluar otro disparo. Si desaparecen los pulsos,
actúa también la lógica independiente de parada: una liberación por sí sola no prueba antibloqueo.
Verificar la columna `antibloqueo` junto con `freno_deg`, `control_norm` y el serial.

Primer ensayo, activado:

```bash
python banco.py control --lote antibloqueo_20261202 --motor 25 --rampa 2500 --periodo 20 --max-freno 159 --kp 0.00347449 --ki 0.000209939 --kd 0 --etiqueta ab --antibloqueo
```

Control sin antibloqueo, después de revisar el primero:

```bash
python banco.py control --lote antibloqueo_20261202 --motor 25 --rampa 2500 --periodo 20 --max-freno 159 --kp 0.00347449 --ki 0.000209939 --kd 0 --etiqueta ab_no
```

Qué esperar: si hay disparo, `antibloqueo=1`, u = 0 y freno ordenado a 90° durante la
liberación; luego se reanuda el PID si sigue habiendo velocidad válida. Si no supera el umbral,
puede completar el ensayo con cero activaciones; eso no demuestra la función de liberación.
Revisar el primer JSON/CSV y serial antes de proponer cambios de código o umbral. Comparar
ambos modos por activaciones, seguimiento, desaceleración estimada, parada y RPM iniciales,
sin presuponer menor error ni menor tiempo. No se requieren cambios de firmware ni reflasheo.

### Revisión del primer antibloqueo y escenario a 600 RPM/s

La captura `e1b2261f` del lote `antibloqueo_20261202` es completa pero tiene cero
activaciones. Se pausa ese protocolo: ninguna ventana válida anterior al fin de la rampa
superó el umbral. La más cercana dio 3712,4 RPM/s frente a 4256,6 RPM/s a 0,642 s.
Frenar fuerte dentro de lo previsto por el modelo no demuestra disparo del antibloqueo.

Se prepara `antibloqueo_rampa600_20261202`: motor 35 %, rampa 600 RPM/s, máximo 155°,
Ts 20 ms y las mismas ganancias finales. Se mantienen k = 2,65309356 s⁻¹, n = 5 y
liberación de 143,333 ms. Las tres referencias TS20 anteriores sin mejoras contienen
5 / 3 / 2 ventanas candidatas por encima del umbral al reproducirlo offline con el ángulo
previo. Sus rutas y hashes están en el nuevo plan. Esto justifica el escenario sin bajar
el margen para forzar disparos; no predice activaciones reales ni prueba bloqueo mecánico.
El máximo general de desaceleración del JSON no sustituye este análisis: puede incluir
muestras posteriores al fin de rampa y transiciones a cero por timeout.

Primero ejecutar una vez y revisar:

```bash
python banco.py control --lote antibloqueo_rampa600_20261202 --motor 35 --rampa 600 --periodo 20 --max-freno 155 --kp 0.00347449 --ki 0.000209939 --kd 0 --etiqueta ab --antibloqueo
```

Si el primer registro permite continuar, el orden previsto es `ab, ab_no, ab_no, ab, ab,
ab_no`. Para `ab_no`, quitar `--antibloqueo` y cambiar a `--etiqueta ab_no`. Son seis
capturas nuevas y alternadas, sin perturbación ni intervención manual. Las referencias
antiguas justifican el escenario, pero no reemplazan los controles nuevos. Una activación
debe acompañarse de liberación a 90° y u = 0, con reanudación si sigue habiendo giro válido;
se analizará si responde a una caída física o si es compatible con ruido. No se requiere
otro componente ni reflasheo para este ensayo.

La primera captura de este lote, `6f0346ac`, está completa y registra una activación:
a 1,481835 s la desaceleración estimada es 3621,5 RPM/s frente al umbral de 3025,4 RPM/s.
Se ordenan 90° y u = 0 durante ocho muestras con `antibloqueo=1`; se reanuda el PID a
1,641828 s, unos 160 ms después, compatible con el tiempo configurado y el muestreo.
IAE = 219,0 RPM·s, RMSE = 96,8 RPM. Las cinco lecturas RPM NaN son posteriores al
primer cero y no entran en estas métricas. Se verificó el disparo y la orden de liberación,
no bloqueo mecánico ni superioridad frente al modo desactivado. Ya se verificaron dos controles desactivados completos, sin NaN ni pérdidas, con IAE
194,0 / 187,4 RPM·s y RMSE 82,3 / 86,7 RPM. No demuestran ventaja del activado con
RPM iniciales diferentes. Las dos capturas activadas siguientes (`8f11de58` y `c3900ffe`)
también están completas y registran una activación cada una: umbrales superados, ocho
muestras de liberación a 90° y u = 0, y reanudación del PID unos 160 ms después.
Las tres activadas dan IAE 209,2 ± 8,8 RPM·s y RMSE 93,9 ± 6,0 RPM; falta el tercer
control desactivado antes de cerrar la comparación. Queda solo `ab_no` en el orden del plan. [Revisión por captura](../datos/identificacion_acrilico_20_40/control/lotes/antibloqueo_rampa600_20261202/resultados.md).

### Cierre de la comparación de antibloqueo (3/3 por modo)

El último control `7a3a5bb3` está completo: 220 filas sin NaN ni pérdidas, con el mismo
perfil y sin mejora activa. Queda completo el orden `ab, ab_no, ab_no, ab, ab, ab_no`.
Las seis capturas suman 1362 filas verificadas contra los seriales; solo hay diez lecturas
RPM NaN en dos activados, todas después del primer cero y fuera del intervalo evaluado.

| Modo (n = 3) | RPM inicial | IAE (RPM·s) | RMSE (RPM) | Tiempo al primer cero (s) |
|---|---:|---:|---:|---:|
| Desactivado | 1929 ± 55 | 189,7 ± 3,7 | 81,9 ± 5,0 | 3,19 ± 0,12 |
| Activado | 1895 ± 105 | 209,2 ± 8,8 | 93,9 ± 6,0 | 3,03 ± 0,18 |

Media ± desviación estándar muestral. Una activación en cada habilitado, ninguna en los
controles; liberación ordenada a 90° y u = 0 durante ocho muestras, seguida de reanudación.
Los umbrales se superan en las tres ventanas reconstruidas. Se demuestra la función del
detector, no bloqueo físico: la causa de las caídas no se aisló del ruido y error de modelo.
El IAE medio sube aproximadamente 10 % y el RMSE 15 % al habilitarlo. El menor tiempo al
primer cero no demuestra ventaja; difieren RPM iniciales y dispersión. No se adopta como
mejora del seguimiento principal ni se ajusta el umbral para favorecer resultados.
La selección del escenario se basó en referencias antiguas y se declara como limitación.
[Informe completo](../datos/identificacion_acrilico_20_40/control/lotes/antibloqueo_rampa600_20261202/resultados.md).
La comparación está incorporada en el abstract, sección VII y conclusiones del artículo;
`articulo/antibloqueo.txt` fija el lote para regenerar macros y `generado/resultados.md`.
El PDF mantiene cuatro páginas incluidas las referencias; no se modificó el firmware.

## 5.8. Archivos, protocolo serie y robustez

Capturas históricas en `datos/<campaña>/control/historico/<fecha>/`; las nuevas se organizan
en `control/lotes/<lote>/<tipo>/<variante>/` con `--lote` ([§3.8](03_ejecucion.md#38-organización-por-lote-y-conservación-de-evidencia)). Prefijos: `PID_` mediciones, `Sim_` simulaciones,
`LA_` lazo abierto; nombre `<tipo>[_<etiqueta>]_m<motor>[_f<θ>]_<fecha>_<id>`. El JSON guarda
modelo, perfil, ganancias, mejoras, parámetros efectivos de la placa (grupos `pid` y `mejoras`), caso
de estudio, líneas inválidas, métricas y si el transporte fue completo. Las campañas no cuentan
capturas con mejoras activas. CSV del modo PID:

```text
tiempo_ms,freno_deg,velocidad_rpm,referencia_rpm,error_rpm,control_norm,saturado,region,perturbacion_deg,antibloqueo
```

Las tres últimas columnas valen 0 con su modo desactivado; las capturas anteriores tienen 7 columnas
y se siguen leyendo. `freno_deg` es el ángulo ordenado, no una
medida de la posición del servo. Los ensayos `ENSAYO` conservan su CSV de tres columnas.

| Comando serie | Argumentos |
|---|---|
| PID | Kp Ki Kd; reinicia curva, modelo y mejoras |
| PIDM | c en rad/s², b en s⁻¹, desaceleración máxima en rad/s² |
| PIDR | pendiente RPM/s, ángulo activo mínimo y máximo |
| PIDF | constante del filtro derivativo, ms |
| PIDP | ángulo y fracción de desaceleración; puntos estrictamente crecientes |
| PIDG | Kp y Ki de la región alta, umbral RPM (0 desactiva); histéresis fija de 5 % |
| PIDX | grados (±20, 0 desactiva), inicio en ms desde el inicio de la rampa |
| PIDA | k en s⁻¹ (0 desactiva), n muestras (1-20), liberación ms (hasta 2000) |
| ENSAYOPID | motor %, espera inicial ms |

- Las configuraciones se rechazan durante aceleración o registro; la placa exige la configuración
  completa antes de arrancar.
- El PID corre en la tarea de adquisición notificada por el temporizador, sin repetir muestras
  perdidas. Una demora mayor a dos periodos, un fallo persistente de lectura o del actuador termina el
  ensayo y libera el freno. Un cero por timeout termina el intervalo inválido, y el segundo de parada
  debe ser continuo, sin NaN intermedios.
- La orden PWM del servo va a una tarea en CPU1 con cola de longitud uno, para que la espera del
  periférico LEDC no bloquee el muestreo ni las interrupciones ópticas de CPU0.
- La PC resincroniza y reintenta `STOP` hasta tres veces, verificando con `STATUS` que el motor esté
  apagado y no haya ensayo activo. No reenvía órdenes que inician movimiento ni puntos de la curva.
  Cada intento deja un `.serial.txt` con todas las líneas recibidas; una fila que no se puede
  interpretar se guarda en `lineas_invalidas` y la captura no se declara completa. No se rellenan ni
  interpolan datos.
