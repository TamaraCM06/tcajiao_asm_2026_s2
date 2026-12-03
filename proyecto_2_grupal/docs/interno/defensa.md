# Defensa del banco de frenado (15 minutos)

Guion interno actualizado con los ensayos del 2 de diciembre de 2026. Se apoya en el
[enunciado](../referencias/enunciado.md), el [artículo](../../articulo/articulo.pdf), los
[resultados generados](../../articulo/generado/resultados.md) y las
[justificaciones y respuestas](justifaciones.md). Los tiempos son una propuesta de ensayo del
grupo, no una división exigida por el profesor. No leer todo el documento en vivo: la tabla de
tiempos es el recorrido y el resto sirve para preparar comandos y responder preguntas.

Primero demostrar lo mínimo del §3; después presentar los extras del §4. Los cinco extras
suman como máximo 15 puntos, sujetos a demostración funcional, datos, análisis y evaluación:
tener una bandera implementada no garantiza puntos ni una mejora de desempeño.

## 1. Preparación antes de la defensa

- Confirmar fijación del disco, protecciones y límite de velocidad, como exige §3. Las fotos
  documentan el montaje; no certifican protecciones ni sustituyen su comprobación. Revisar la
  holgura del freno solo con el motor desconectado y el disco detenido.
- Completar con el grupo materiales y medidas del disco/pastilla y contexto del montaje. La foto
  ya está en el artículo; el recuadro azul todavía tiene texto por completar.
- Tener el firmware que se probó en el banco. Cambiar documentación no exige reflashear.
  Si se cambia firmware: prueba que reproduzca el problema, corrección, pruebas, compilación y
  recién entonces flasheo y verificación. No estrenar cambios de control durante la defensa.
- Cerrar monitores y consolas que ocupen el puerto; una sola aplicación debe abrirlo.
- Abrir previamente el PDF, `resultados.md`, los informes de perturbación/antibloqueo y las gráficas
  elegidas. Preparar los comandos sin ejecutarlos hasta que el operador confirme el montaje.
- Distribuir tareas: una persona opera el banco; otra explica modelo/sintonía; otra presenta
  comparaciones y extras. Si son cuatro, la cuarta controla tiempo y abre las evidencias.
  Todos deben poder explicar la cadena completa.

Desde `proyecto_2_grupal`, comprobaciones sin movimiento:

```bash
python banco.py pruebas
python banco.py compilar
python banco.py control --lote entrega_20261202 --estudio --listar
python banco.py control --lote entrega_20261202 --final --listar
python banco.py control --lote muestreo_20261202 --ganancias-de entrega_20261202 --muestreo --listar
MUESTREO=muestreo_20261202 REGIONES=regiones_20261202 articulo/compilar.sh
```

El último cierre verificado dio 114 pruebas aprobadas, una omitida por entorno gráfico, firmware
compilado y artículo de cuatro páginas incluidas referencias. Estos números describen esa
verificación; comprobar la salida si se vuelve a ejecutar. `--listar` consulta cobertura, no hace
ensayos. Un A–F vacío en el lote final no invalida sus campañas específicas.

Preparar una copia para mostrar la predicción sin sobrescribir los derivados del lote original:

```bash
mkdir -p salidas/defensa_20261202
cp datos/identificacion_acrilico_20_40/control/lotes/entrega_20261202/comparacion/LA_m35/LA_m35_f137.4_20261202_050316_173747_3b0bba8f.csv salidas/defensa_20261202/validacion_la.csv
```

Los comandos siguientes son Bash/Linux. Si falla la detección automática, agregar al comando de
`banco.py` `-p /dev/ttyUSB0` solo después de comprobar que ese es el puerto; en Windows usar el COM
real. El mensaje de detección del CP2102 no basta para demostrar que se creó o se puede abrir el
puerto; ver el diagnóstico en [justifaciones.md](justifaciones.md#10-dudas-de-ejecución-y-evidencia).

## 2. Orden propuesto y tiempo

| Tiempo acumulado | Presentación / acción | Requisito y evidencia |
|---|---|---|
| 0:00–1:00 | Mostrar montaje, sensor, actuador, fuentes y alcance | §1, §2.2 y protección de §3; foto y esquema |
| 1:00–3:00 | Giro, RPM y dos frenados fijos desde consola | §3, puntos 1–3: sensor, freno variable y registro |
| 3:00–5:00 | Un PID con ganancias finales y un lazo abierto equivalente | §3, puntos 4–6; abrir también la tabla final a dos velocidades |
| 5:00–7:00 | Modelo, referencia, periodo, ganancias y elección BASE | §2.3–2.5 y §3, punto 7; ecuaciones y tabla de sintonía |
| 7:00–8:00 | Periodo 40 ms frente a 20 ms | Extra §4.2; seis capturas ya medidas |
| 8:00–9:00 | Regiones y cambio de juego de ganancias | Extra §4.3; bandera y tabla comparativa |
| 9:00–10:00 | Perturbación programada de +2° | Extra §4.4; efecto, orden del PID y límite de recuperación |
| 10:00–12:00 | Antibloqueo a rampa habitual | Extra §4.1; disparo, liberación y reanudación; comparación 3 contra 3 |
| 12:00–13:30 | Flujo de identificación y predicción de un ensayo separado | Extra §4.5; plan, modelo y predicción reproducida |
| 13:30–15:00 | Conclusiones, limitaciones y preguntas | §6; dejar claro qué se comprobó y qué no |

Ensayar este orden antes de presentarlo: la estabilización puede durar más de lo esperado.
Cada ejecución de `control` individual hace **un** ensayo y pide Enter; `--repeticiones 3` no
convierte los comandos individuales de extras en una campaña automática. No repetir las 15
sintonías ni las seis capturas de cada comparación dentro de los 15 minutos. Mostrar una ejecución
y la evidencia comparativa ya recogida. Si falta tiempo, priorizar lo mínimo antes de ampliar extras.

## 3. Demostración mínima en vivo

### 3.1. Giro, sensor, intensidad de freno y registro

```bash
python banco.py consola --nombre Defensa_20261202
```

Dentro de la consola, ejecutar de uno en uno y esperar a que termine cada ensayo:

```text
estado
motor 35
estado
parar
ensayo 35 140
ensayo 35 152
salir
```

Señalar las RPM medidas durante el giro; el 35 % es PWM, no una consigna de RPM. Mostrar que los
ángulos de 140° y 152° producen intensidades distintas, sin prometer una pendiente exacta.
Las capturas quedan con nombres `datos/Defensa_20261202_m35_f140_NN.*` y
`datos/Defensa_20261202_m35_f152_NN.*`; comprobar los nombres impresos. Son CSV de tres columnas
(tiempo, orden del freno y RPM), con JSON y PNG. No atribuirles las diez columnas del PID.
Después de `parar`, esperar a que el disco se detenga antes del ensayo siguiente.
Salir de la consola antes de abrir el puerto con otro comando.

### 3.2. PID final y referencia decreciente

```bash
python banco.py control --lote defensa_20261202 --etiqueta pid --motor 35 --rampa 600 --periodo 20 --max-freno 155 --kp 0.00347449 --ki 0.000209939 --kd 0
```

Explicar mientras se abre la gráfica: el motor se corta, se esperan 300 ms y la medida de ese
instante inicia `ref = max(0, RPM0 - 600*t)`. El ESP32 calcula la acción cada 20 ms; la PC registra
y representa. Antes del inicio de la rampa, referencia y medida coinciden por construcción, no por
seguimiento perfecto. Señalar referencia, velocidad, error y orden de freno. Error negativo significa
que el disco va por debajo de la referencia y corresponde reducir el frenado.

### 3.3. Lazo abierto con freno fijo

```bash
python banco.py control --lote defensa_20261202 --etiqueta la --motor 35 --rampa 600 --periodo 20 --max-freno 155 --lazo-abierto
```

El ángulo se calcula con el modelo y la meseta identificada para ese PWM; quedó en 137,4° en la
comparación medida al 35 %. Luego se mantiene fijo: no corrige según el error. El CSV de lazo
abierto tiene tres columnas; las métricas reconstruyen una referencia de comparación con la misma
pendiente, desde la velocidad inicial medida. No afirmar que el lazo abierto recibió una referencia
realimentada ni que registró saturación.

Abrir «Comparación final» de `resultados.md`: contiene tres repeticiones por cada una de cuatro
condiciones (PID/LA × 35/25 %), doce capturas en total. La demostración de hoy no reemplaza esa
comparación. Al 35 % el IAE es parecido (253 frente a 258 RPM·s); al 25 % baja de 150 a 92 RPM·s.
El mismo PWM no aseguró RPM iniciales equivalentes, especialmente al nivel bajo. Los tres PID de
35 % se reutilizaron de BASE, sin alternarlos temporalmente con LA. Es una comparación descriptiva.

## 4. Explicación del modelo y de las ganancias (dos minutos)

1. **Modelo identificado:** `dRPM/dt = -c - b*RPM - a` y `tau*da/dt + a = D(angulo)`.
   Las caídas libres identifican fricción; los escalones identifican mapa y respuesta del freno.
   El mapa tiene zona muerta, por lo que no se supone lineal en todo el recorrido.
2. **Validez:** cuatro capturas separadas del ajuste dan RMSE relativo medio cercano al 9 %.
   La dinámica rápida de alta velocidad está poco resuelta y el estimador limita el final del frenado.
3. **Diseño inicial:** Ki = Kp*b y Kp*Dmax = 1/(4*tau_d) en el lazo auxiliar planta–PI,
   con tau_d ≈ 420 ms. El PI con anticipación se estudia además en su modelo local completo;
   no confundir sus polos con los del lazo auxiliar ni prometer estabilidad global.
4. **Sintonía:** Kp se estudió históricamente; el lote final comparó BASE, I0, I4, D1 y D3,
   tres veces cada una. Filtrar saturación y cruces en cada repetición, luego minimizar IAE medio.
   D1 tuvo menor IAE, pero una repetición superó el límite de cruces. Se eligió BASE:
   **Kp=0,00347449; Ki=0,000209939; Kd=0**. BASE no significa diseño original.
5. **Muestreo:** 20 ms coincide con la trama nominal del servo, pero no implica posición instantánea.
   Hay unas 21 muestras por el tau lento; a 40 ms, unas 10,5. El ensayo de periodos compara ambos.

Respuesta corta al resultado principal: «Se obtuvo seguimiento realimentado y un estudio
experimental; la ventaja frente al freno fijo depende del nivel y no se demostró superioridad general».
Detalles y respuestas largas: [justifaciones.md](justifaciones.md).

## 5. Extras: ejecución y explicación honesta

Todos los comandos usan un lote **nuevo de defensa**, preservando las campañas evaluadas.
Las ganancias finales se pasan explícitamente: omitirlas vuelve al diseño calculado por el programa.
No combinar extras en un mismo ensayo si se pretende atribuir un efecto a uno de ellos.

### 5.1. Periodos de muestreo — §4.2, hasta 3 puntos

```bash
python banco.py control --lote defensa_20261202 --etiqueta ts40 --motor 35 --rampa 600 --periodo 40 --max-freno 155 --kp 0.00347449 --ki 0.000209939 --kd 0
```

Comparar visualmente con el PID de 20 ms del paso 3.2 y abrir el lote `muestreo_20261202`:
3/3 a 20 ms y 3/3 a 40 ms, mismas ganancias. IAE 248±64 frente a 225±24 RPM·s; RMSE
103,5±18,0 frente a 92,1±8,5 RPM. Ambos modelos locales son estables. Decir: «40 ms tuvo menor
error registrado en este lote; no se demostró que sea mejor en todo el rango ni que mida los picos
igual que 20 ms». Se conserva 20 ms como configuración final previamente validada.

### 5.2. Regiones — §4.3, hasta 3 puntos

```bash
python banco.py control --lote defensa_20261202 --etiqueta reg --motor 35 --rampa 600 --periodo 20 --max-freno 155 --kp 0.00347449 --ki 0.000209939 --kd 0 --regiones
```

Mostrar `region` en CSV y ambos juegos recibidos en JSON. La baja usa BASE; la alta usa
Kp≈0,012004731 y Ki≈0,001088042, derivados del modelo rápido con su banda de sensibilidad.
Umbral central 1380,3 RPM e histéresis ±5 %; no cambian las ganancias en cada muestra por
identificación automática. Lote `regiones_20261202`: se verificaron 5/3/1 conmutaciones;
IAE subió de 248 a 268 RPM·s y la saturación de 0,8 % a 7,1 %. No decir «menor error» sin
especificar indicador: el RMSE solo bajó de 103,5 a 102,2 RPM. Se implementó y comparó,
sin ventaja uniforme que justifique sustituir el PI fijo.

### 5.3. Perturbación — §4.4, hasta 2 puntos

```bash
python banco.py control --lote defensa_20261202 --etiqueta pert2 --motor 35 --rampa 600 --periodo 20 --max-freno 155 --kp 0.00347449 --ki 0.000209939 --kd 0 --perturbacion 2 --perturbacion-inicio 1000
```

Mostrar `perturbacion_deg`: desde un segundo después del inicio de la rampa se suman +2° a la
orden, solo mientras u>0. No tocar el disco: el cambio es programado y queda registrado.
Es una perturbación de actuador; no se midió par externo. El PID observa las RPM y puede reducir
su orden, pero el offset permanece mientras pida freno. Comparar los dos lotes publicados:
+2° da IAE 311±52 y RMSE 143,0±10,2; +3° da 367±22 y 159,1±18,3. Las referencias previas
sin perturbación dan 248±64 y 103,5±18,0, con otras RPM iniciales. No es una elección de amplitud
óptima ni una comparación causal aislada. La recuperación del JSON es el primer retorno de cinco
muestras a la banda del **error previo**, que puede ser negativo. No prometer recuperación sostenida.

### 5.4. Antibloqueo simplificado — §4.1, hasta 5 puntos

```bash
python banco.py control --lote defensa_20261202 --etiqueta ab --motor 35 --rampa 600 --periodo 20 --max-freno 155 --kp 0.00347449 --ki 0.000209939 --kd 0 --antibloqueo
```

El control desactivado tiene el perfil del paso 3.2. Si hay tiempo, repetir ese perfil con
`--etiqueta ab_no`, sin `--antibloqueo`. La comparación cuantitativa es la campaña guardada
`antibloqueo_rampa600_20261202`, tres por modo, con orden `ab, ab_no, ab_no, ab, ab, ab_no`.

Mostrar el criterio: desaceleración en cinco intervalos > fricción prevista + freno previo +
k*RPM, con k=2,6531 s⁻¹ y ventana de unos 100 ms. Si dispara, **libera** a 90° y u=0;
no aprieta más. Se configuraron 143,333 ms, observados como unos 160 ms por muestreo. Después
reanuda y exige seis lecturas nuevas antes de volver a evaluar.

En las tres capturas medidas hubo una activación por ensayo, ocho muestras de liberación y
reanudación. IAE activado/desactivado: 209±9 / 190±4 RPM·s; RMSE 93,9±6,0 / 81,9±5,0 RPM.
Decir: «Funcionó la respuesta del detector; no mejoró el seguimiento y no identifica bloqueo físico
frente a ruido». El nuevo ensayo puede no activarse. Si ocurre, mostrar su bandera cero y la
captura `6f0346ac` a 1,482 s como evidencia previa; no fingir activación, bajar el umbral ni tocar
el disco para forzarla. El escenario rápido de 2500 RPM/s no activó y también está conservado.

### 5.5. Identificación semiautomática — §4.5, hasta 2 puntos

Mostrar `herramientas/plan_identificacion.csv`, `datos/identificacion_acrilico_20_40/indice.csv`,
`niveles.json` y `modelo/modelo.json`. Explicar el flujo real:

```text
banco.py pid → barrido y entradas conocidas, con confirmaciones del operador
banco.py modelo → ajuste y validación en MATLAB/Octave
banco.py predecir → ensayo separado, sin volver a ajustar el modelo
```

No relanzar toda la identificación ni sobrescribir el modelo congelado durante la defensa.
`control --listar` muestra cobertura de control, **no** demuestra la adquisición/identificación.
Ejecutar sobre la copia preparada:

```bash
python banco.py predecir --archivo salidas/defensa_20261202/validacion_la.csv --sin-abrir-grafica
```

Abrir `salidas/defensa_20261202/validacion_la_prediccion.png`. La fuente es el ensayo LA
`3b0bba8f`, separado del ajuste: RMSE 123,7 RPM, 6,8 % de su velocidad inicial; parada medida
3,30 s y predicha 3,08 s. Reproducirlo no genera una medición nueva. Si el profesor pide una
predicción sobre un ensayo adquirido en ese momento, usar el CSV LA del paso 3.3 y declarar su
resultado real, aunque difiera; no afirmar 6,8 % para cualquier captura.

## 6. Evidencias para abrir y preguntas previsibles

| Tema | Archivo o ubicación |
|---|---|
| Artículo y resumen general | `articulo/articulo.pdf`; `articulo/generado/resultados.md` |
| Fotos y esquema | `articulo/figuras/`; `docs/conexiones_esp32.svg` |
| Modelo y validez | `datos/identificacion_acrilico_20_40/modelo/modelo.json`; `docs/04_modelo.md` |
| Ganancias elegidas y criterio | `control/lotes/entrega_20261202/sintonia.json`, dentro de la campaña |
| Regiones y periodos | `resultados.md`, apartados propios; planes de los lotes correspondientes |
| Perturbaciones | Informes `resultados.md` de `perturbacion2_repeticion_20261202` y `perturbacion3_20261202` |
| Antibloqueo | `control/lotes/antibloqueo_rampa600_20261202/resultados.md` y captura `6f0346ac` |
| Dudas conceptuales | [justifaciones.md](justifaciones.md): rampa, ganancias, métricas, extras y anomalías |

Ante una diferencia en vivo: conservar captura, identificar si es registro incompleto, NaN,
primer cero o comportamiento de control, y contrastar JSON/serial antes de atribuir una causa.
Una captura anterior sirve para explicar lo ya medido, pero no sustituye el funcionamiento en
vivo exigido por §3. No improvisar arreglos ni asegurar que una caída de RPM fue bloqueo físico.

## 7. Cierre que debe poder explicar todo el grupo

«El sistema ejecuta PID digital y registra el frenado real. La sintonía escogió PI fijo con un
criterio explícito; no prometemos superioridad en todas las condiciones. Los extras se
implementaron y compararon: 40 ms tuvo menor error registrado, regiones no dio mejora uniforme,
la perturbación mostró compensación parcial y el antibloqueo liberó sin mejorar el seguimiento.
No medimos deslizamiento vehicular. Las RPM iniciales, ruido y comportamiento cerca de la parada
limitan las conclusiones».

Antes de entregar: terminar el contexto azul y verificar protecciones; confirmar nombre del repo y
acceso del profesor; integrar siguiendo el flujo de ramas y crear la etiqueta final. No se realizan
fusiones ni se afirma que se completaron solo por tener este guion.


## Revisión de cobertura después de la comparación (2 de diciembre de 2026)

Lote `entrega_20261202`: 15 capturas de sintonía y 12 capturas de comparación
(tres PID de 35 % reutilizados de BASE; nueve capturas finales nuevas). No se descartan intentos
ni se modifican los originales. «Listo» indica evidencia en el repositorio, no reemplaza la defensa.

| Requisito del enunciado | Código o evidencia | Documentación/artículo | Estado |
|---|---|---|---|
| §1: disco, motor, freno, sensor, microcontrolador y registro | `firmware/src/{motor,servo_freno,sensor_optico,aplicacion}.c`; CSV reales | `docs/01_conexiones.md`, secciones 03 y 05 | listo |
| §1: freno unilateral y referencias alcanzables | `controlar_pid`, `pid_rampa_no_alcanzable`, saturación y anti-windup | `docs/05_control.md` §5.1; sección 05 | listo |
| §2.1: literatura, rotación, fricción, identificación y PID | No aplica código | Sección 02, citas y `referencias.bib` | listo |
| §2.2: materiales, esquema y planta reproducible | `sdkconfig.defaults`, esquema SVG, capturas | `docs/01_conexiones.md`, sección 03 | foto incorporada; falta texto: materiales/medidas confirmadas, protecciones y evolución del montaje a cargo del grupo |
| §2.2: arranque y frenado variable | Barrido y capturas de identificación | `docs/04_modelo.md`; secciones 03–04 | listo; repetibilidad inicial limitada, declarada |
| §2.3: entradas conocidas, modelo y límites | `campana_identificacion.py`, `modelo_planta.m`, `identificar_csv.m`; 32 completos | `docs/04_modelo.md`, sección 04 | listo |
| §2.3: validación independiente, polos, ceros y muestreo | Cuatro validaciones y `modelo.json` | `docs/04_modelo.md`, sección 04 | listo |
| §2.4: PID discreto, límites, filtro y anti-windup | `pid_controller.c`, `controlar_pid` y pruebas | `docs/05_control.md`, sección 05 | listo |
| §2.4: parámetros y polos del controlador/lazo | Diseño auxiliar y `polos_pi_con_anticipacion`, contrastado con estado discreto | Sección 05 distingue ambos análisis; modelo local sin saturación | listo dentro del alcance declarado |
| §2.5: estudio de Kp, Ki y Kd | Kp en histórico; Ki/Kd con 3 repeticiones por variante en lote nuevo | Sección 06, `resultados.md` | listo |
| §2.5: ganancias elegidas y justificación | `control/lotes/entrega_20261202/sintonia.json`, hashes y fuentes | Sección 06; observaciones de §5.5 | listo: BASE; no se afirma óptimo global |
| §2.6: tres repeticiones, dos velocidades, LA frente a PID | 3/3 en las cuatro condiciones | Tabla final, figura comparativa y sección 07 | listo en cantidad y señales |
| §2.6: condiciones iniciales equivalentes | RPM iniciales en JSON y CSV; dispersión mayor al nivel bajo | Sección 07 y observaciones de §5.5 | falta medir si se exige equivalencia estricta: banda previa y nueva comparación controlada |
| §2.6: IAE/RMSE, tiempo, oscilaciones, saturación y variabilidad | `metricas_control.py`; JSON y tablas | Sección 07; saturación LA no disponible, declarada | listo para los indicadores registrados; limitaciones explícitas |
| §2.6: menor tiempo no demuestra mejor ABS | No aplica código | Sección 07 | listo |
| §3: demostración en vivo y explicación del sistema | Capturas y pruebas acreditan ejecución; falta defensa | Guion de esta página y documentación | falta medir: demostración en vivo y verificación de protecciones |
| §4.1: antibloqueo simplificado | `antibloqueo_libera`, PIDA; lote `antibloqueo_rampa600_20261202`, 3/3 por modo, una activación por habilitado | `docs/05_control.md` §5.7, informe del lote y artículo sección VII | listo en código, datos y análisis: liberación/reanudación verificadas, sin ventaja de seguimiento ni bloqueo físico demostrado; falta defensa |
| §4.2: comparación de periodos | Lote `muestreo_20261202`: 3/3 a 20 ms y 3/3 a 40 ms, ganancias finales iguales | `resultados.md` y `docs/05_control.md` §5.7 | listo en implementación, datos y análisis; falta demostrarlo en defensa |
| §4.3: regiones | `actualizar_region`, PIDG; lote `regiones_20261202`, 3/3 frente a referencias TS20 | §5.7 y `resultados.md`: conmutación verificada, sin ventaja uniforme | listo en implementación, datos y análisis; falta demostración en defensa |
| §4.4: perturbación reproducible | PIDX; lotes `perturbacion3_20261202` y `perturbacion2_repeticion_20261202`, 3/3 cada uno, referencias TS20 verificadas | §5.7, informes de los lotes, `resultados.md` y sección VII del artículo | listo en datos, análisis y artículo: compensación parcial, sin recuperación robusta de la rampa; distinguir banda del error previo; falta defensa |
| §4.5: identificación semiautomática y predicción nueva | Adquisición/ajuste; predicción de LA terminado en `3b0bba8f` | `resultados.md`, §5.5: RMSE 6,8 %, tiempos 3,30/3,08 s | listo en código/datos/análisis; demostrar el flujo en defensa |
| §5: trabajo incremental, equipo y ramas | Historial con varios autores; `master` y `development` | Repositorio | listo en evidencia local; verificar acceso del profesor |
| §5: nombre, integración y etiqueta de entrega | Nombre actual termina `_s2`, enunciado dice `_s1`; entrega aún en rama de trabajo | Enunciado §5 | falta texto: confirmar convención/acceso; pendiente integración y etiqueta final del grupo |
| §6: artículo IEEE, abstract inglés y seis keywords | LaTeX y generador desde datos | Abstract con 183 palabras aproximadas; artículo completo | listo: PDF recompilado de 4 páginas, incluidas referencias |
| §6: resultados, conclusiones y recomendaciones | Tablas y macros derivadas de CSV/JSON | Secciones 06–08, sin pendientes de análisis | listo; contexto azul a cargo del grupo |
| §6: defensa y entrega de fuentes | Código, evidencia y artículo locales | Este guion | falta medir: defensa y cierre de entrega |

Las mejoras del §4 son opcionales y no sustituyen lo básico. No se declara una mejora uniforme:
al 25 % los errores medios del PID son menores; al 35 % el IAE es comparable y el RMSE algo mayor.
La equivalencia inicial y la dispersión impiden una conclusión causal o estadística fuerte.
