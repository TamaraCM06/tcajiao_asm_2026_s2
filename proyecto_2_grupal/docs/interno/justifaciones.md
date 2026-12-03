# Justificaciones y respuestas para entender y defender el banco

Este documento reúne las dudas discutidas durante los ensayos y las respuestas contrastadas con
el código y los resultados finales. No es una transcripción literal: corrige explicaciones
preliminares que los datos posteriores matizaron. Nombre del archivo conservado como se solicitó:
`justifaciones.md`. Para el orden y comandos de presentación, usar [defensa.md](defensa.md).

Fuentes principales: [enunciado](../referencias/enunciado.md), [modelo](../04_modelo.md),
[control](../05_control.md), [resultados generados](../../articulo/generado/resultados.md),
[sintonía final](../../datos/identificacion_acrilico_20_40/control/lotes/entrega_20261202/sintonia.json),
[código del lazo](../../firmware/src/aplicacion.c), [núcleo PID](../../firmware/src/pid_controller.c)
y [métricas](../../herramientas/metricas_control.py). Las cifras son de los lotes publicados;
una ejecución nueva puede dar otro resultado.

## 1. Qué pide el proyecto y qué decidimos nosotros

### Objetivo del control

Se busca que la velocidad medida siga una trayectoria decreciente definida, aplicando el freno
con un PID digital en ESP32. No se busca simplemente detener el disco en el menor tiempo.
El motor lo acelera antes del ensayo y luego se desconecta; el controlador actúa sobre el freno.
El §1 permite esta planta sencilla y advierte que el freno puede quitar energía, pero no aportarla.

### PID de frenado y ABS son alcances distintos

El PID intenta seguir la referencia. El extra de antibloqueo simplificado puede interrumpirlo para
liberar temporalmente el freno ante una caída anormal medida. Un ABS vehicular necesita además
estimar velocidad del vehículo para calcular deslizamiento rueda–vehículo; el banco no dispone de
esa medición. Por eso no presentamos una reducción del tiempo ni una bandera activa como prueba
de mejor ABS vehicular.

### Qué ensayos son requisitos y cuáles son decisiones experimentales

| Actividad | Qué pide el enunciado | Qué hicimos |
|---|---|---|
| Identificación | §2.3: entradas conocidas, modelo local, validación independiente y muestreo | Caídas libres y escalones, mapa de freno y respuesta por niveles |
| Sintonía | §2.5: estudiar Kp, Ki, Kd y justificar las ganancias finales | Estudio previo de Kp y cinco variantes de Ki/Kd con tres repeticiones |
| Comparación final | §2.6: LA fijo frente a PID, dos velocidades y al menos tres repeticiones por condición | Cuatro condiciones, doce capturas; se declaran diferencias iniciales |
| Periodos | Extra §4.2: dos configuraciones y comparación | 20 y 40 ms, tres capturas por periodo |
| Regiones | Extra §4.3: ganancias según operación y comparación | Alta/baja con histéresis, tres capturas y referencias fijas |
| Perturbación | Extra §4.4: perturbación reproducible y evaluación de recuperación | Offset de actuador +2° y +3°, tres capturas por amplitud |
| Antibloqueo | Extra §4.1: umbral justificado, liberación/modulación y comparación | Tres habilitados y tres controles, mismo perfil |
| Automatización | Extra §4.5: adquisición/ajuste semiautomáticos y predicción nueva | Campaña, ajuste y predicción de un LA separado del ajuste |

Los nombres BASE/I0/I4/D1/D3, la rampa de 600 RPM/s, los porcentajes PWM, las amplitudes y
los filtros de selección no vienen impuestos literalmente. Son decisiones documentadas para
estudiar lo solicitado. Los extras son opcionales, solo se habilitan si funciona lo básico y su
bonificación no es automática.

### Qué significa «tres repeticiones por condición»

En §2.6 significa repetir cada combinación del experimento final: PID a velocidad alta, LA a alta,
PID a baja y LA a baja. Son 4×3=12 capturas. No exige literalmente tres por cada sintonía.
También decidimos usar tres por variante y por configuración de extras para observar variabilidad
sin decidir por una sola captura. Las tres repeticiones no eliminan por sí solas el sesgo ambiental.

## 2. Planta, modelo y referencia

### De dónde sale el modelo

Se mide primero qué pasa al cortar el motor sin zapata: fricción del eje. Después se aplican
ángulos conocidos y se identifica la desaceleración adicional del freno y su respuesta temporal.
Se separan datos de ajuste y validación; no se usa el mismo ensayo para ajustar y presumir
predicción independiente. El flujo y grupos están en [04_modelo.md](../04_modelo.md).

El modelo usado es:

```text
dRPM/dt = -c - b*RPM - a
tau*da/dt + a = D(angulo)
```

D es un mapa monotónico medido con zona muerta, no una proporcionalidad entre grados y fuerza.
El servo, el contacto y el estimador introducen dinámica. No se midió par, por lo que no se separa
la inercia del disco de todos los pares físicos usando únicamente estos datos.

### Por qué no usamos una función de transferencia global

Cambian el contacto, la pendiente del mapa, la dinámica con velocidad y la fricción cerca de cero.
La inversa D⁻¹ convierte una desaceleración solicitada en ángulo y permite un modelo local
`-Dmax/((s+b)*(tau*s+1))`. Esa linealización no garantiza el comportamiento al saturar, cambiar de
régimen o detenerse. La respuesta rápida alta, estimada cerca de 36 ms, está poco resuelta con el
muestreo usado; no debe presentarse con certeza equivalente al tau lento de unos 420 ms.

### Qué deciden los parámetros de la rampa

`--motor 35` es el PWM empleado para acelerar; no significa 35 RPM ni asegura una RPM fija.
`--rampa 600` significa que la referencia baja 600 RPM cada segundo. `--max-freno 155` limita
el ángulo PID y determina Dmax y la normalización del mapa. `--periodo 20` significa actualizar
cada 20 ms. Las ganancias son otros parámetros, independientes de la pendiente de referencia.

Tras cortar el motor se esperan 300 ms. La medida de entonces fija RPM0 y el reloj de la rampa:

```text
RPM_ref(t) = max(0, RPM0 - alfa*t)
```

Con RPM0=1800 y alfa=600, la referencia tarda 3 s en llegar a cero; es un ejemplo aritmético,
no una medición nueva. Antes de la rampa, referencia y medida se copian entre sí.

### Por qué una rampa lineal y no exponencial

§2.4 exige una trayectoria decreciente físicamente realizable; no exige una exponencial.
La lineal ofrece pendiente constante, comparación sencilla y una anticipación calculable con el
modelo. La pendiente de 600 RPM/s se eligió para el escenario identificado y se contrastó en el
banco. No es una pendiente óptima universal. Una exponencial sería otro diseño a implementar,
verificar y comparar, especialmente cerca de velocidades bajas.

### Qué hace realizable la referencia

El firmware exige al inicio `c+b*RPM0 <= alfa <= c+Dmax`. Evita pedir una bajada más lenta que
la fricción libre inicial o demasiado exigente para el freno previsto. Es una comprobación basada
en el modelo, no garantía de seguimiento perfecto frente a ruido, cambios de roce o dinámica.
Si el disco pierde demasiada velocidad, el controlador puede liberar antes, pero no devolverle
la energía perdida. La referencia descendente podría alcanzarlo después; no se justifica cualquier
desvío diciendo únicamente que el freno es unilateral.

### Por qué no es lo mismo PWM que condiciones iniciales equivalentes

La alimentación, carga y variabilidad de medición influyen en la velocidad. En la comparación
final, al 25 % los PID comenzaron en 1149±145 RPM y los LA en 1075±83 RPM. Se usó el mismo
PWM, pero eso no demuestra equivalencia estricta. Una mejora del protocolo sería fijar previamente
una banda de RPM aceptables y alternar modos, conservando todos los intentos.

## 3. Ganancias: origen, significado y elección

### Qué se calcula en tiempo real y qué permanece fijo

En cada periodo cambian la medida, la referencia, el error, el integral y la orden de freno.
En el PID fijo, Kp/Ki/Kd permanecen como se configuraron. Sintonizar significa elegir esos pesos;
controlar significa calcular la acción con ellos. No se recalculan ganancias por ensayo o instante
para que coincida automáticamente con una trayectoria. El modo por regiones cambia entre juegos
prefijados, no identifica ganancias óptimas en línea.

### Qué significan P, I y D en este banco

Se usa `e = velocidad - referencia`, convertido a rad/s en el PID; no invertir el signo al explicarlo.

| Término | Qué aporta | Límite o riesgo |
|---|---|---|
| Kp·e | Corrección proporcional al error actual; e positivo pide más freno | Con ruido o Kp alto puede producir cambios bruscos de orden |
| Integral | Acumula Ki·Ts·e para compensar error persistente | Puede acumular una orden inadecuada si no se limita; actúa con el tiempo |
| Derivativo | Reacciona a la variación de la medida, con filtro | Amplifica fluctuaciones; en una rampa descendente no debe interpretarse solo como error de seguimiento |

Ki no mide «cuánto error había en el pasado»: pesa cómo se acumulan las muestras. Subir Kp o Ki
no cambia la velocidad medida ni hace que el programa crea que el error es mayor. Cambia la
acción que asigna al mismo error.

### De dónde salieron las ganancias iniciales de diseño

[derivados_modelo.py](../../herramientas/derivados_modelo.py), función `ganancias_base`, toma
`tau_d = max(tau_alto, tau_bajo, Ts)` y usa:

```text
Kp*Dmax = 1/(4*tau_d)       Dmax en rad/s²
Ki = Kp*b
Kd = 0
Tf = max(Ts, tau_d/2)
```

Ki/Kp aproxima la cancelación del polo de fricción y la primera relación da amortiguamiento
crítico en el lazo auxiliar continuo planta–PI. Con máximo 155°, resultan aproximadamente
Kp=0,00231633, Ki=0,000209939 y Kd=0. Se parte sin D por el ruido, pero luego se ensaya D.
No son números exigidos por el enunciado ni óptimos demostrados. El JSON de cada ensayo
(`perfil` y configuración recibida) es la fuente de lo que realmente se usó: Dmax y el perfil
pueden cambiar al modificar el máximo del freno. No copiar indiscriminadamente un campo `pid`
del modelo nominal como si fuera el perfil final de toda captura.

El análisis de polos del PI final incluye también la dependencia de la anticipación con la
velocidad. No confundir el diseño auxiliar sin esa dependencia con el lazo completo implementado;
[05_control.md §5.2](../05_control.md#52-ganancias-y-su-justificación) explica ambos.

### Qué es la anticipación y por qué el PID no empieza desde cero

La orden suma una estimación de frenado necesario,
`u_ff = sat((alfa-c-b*velocidad)/Dmax)`, a la corrección PI/D. Eso evita pedir al integral que
construya por sí solo toda la acción para seguir la rampa. Aunque e sea negativo, el total puede
seguir positivo porque la anticipación aún solicita freno. Un total que aumenta no implica que
la contribución correctora del PI tenga el signo incorrecto.

### Qué significan BASE, I0, I4, D1 y D3

En el estudio se fija Kp a 1,5 veces el diseño inicial y se modifica un término cada vez:

| Variante | Kp | Ki | Kd | Qué pregunta responde |
|---|---:|---:|---:|---|
| BASE | 0,00347449 | 0,000209939 | 0 | Referencia de comparación del estudio |
| I0 | 0,00347449 | 0 | 0 | Qué ocurre al quitar el integral |
| I4 | 0,00347449 | 0,000839756 | 0 | Qué ocurre al multiplicar por cuatro el integral inicial |
| D1 | 0,00347449 | 0,000209939 | 0,0001 | Efecto de una primera acción derivativa |
| D3 | 0,00347449 | 0,000209939 | 0,0003 | Efecto de una acción derivativa mayor |

BASE se llama así porque es el caso de referencia, no porque conserve todas las ganancias del
modelo original. Sus nombres son etiquetas del experimento. Los valores se pasan para errores en
rad/s y acción normalizada; no son grados de servo por RPM.

### Por qué primero variar términos por separado y luego, si procede, combinarlos

Mantener lo demás fijo ayuda a atribuir cambios a un término. Al mezclar Ki de una variante y Kd
de otra se crea una configuración nueva, cuyo resultado no se deduce sumando los anteriores.
Es válido ampliar una búsqueda si se define y mide el nuevo protocolo, pero no afirmar que una
combinación es mejor sin probarla ni escoger solo las capturas favorables.

### Por qué se eligió BASE si D1 tuvo menos error

El criterio fue: saturación <20 % y como mucho dos cruces en **cada repetición**; entre variantes
admisibles, menor IAE medio. D1 tuvo IAE 227±75 RPM·s frente a BASE 253±52, pero una repetición
tuvo tres cruces. BASE cumplió las tres y ganó frente a I0 e I4 admisibles. El orden del criterio
importa: no se elige primero el menor error y después se ignoran sus incumplimientos.

Las ganancias finales son Kp=0,00347449, Ki=0,000209939 y Kd=0. No se eligieron las originales
sin estudiar nada: aumentó Kp, se probó quitar/aumentar I y agregar D. Un PI es un resultado válido
si Kd=0 se justifica, como permite §2.5. No se demostró un óptimo global ni se exige literalmente
el umbral de dos cruces en el enunciado; es nuestro criterio experimental.

### Si cambia la trayectoria o la velocidad, ¿hay que cambiar ganancias?

El mismo PI puede funcionar en varias condiciones; la anticipación ya usa la pendiente elegida.
Eso no asegura desempeño igual para cualquier trayectoria. Una planta no lineal puede requerir
otra sintonía o regiones, que deben validarse. Para comparar un parámetro conviene conservar las
ganancias; para rediseñarlas hace falta otro estudio, no variar varios factores sin registrarlo.

### Anti-windup no es antibloqueo

Anti-windup evita integrar cuando la salida está saturada y el error empuja más hacia ese límite.
No detecta bloqueo ni genera por sí mismo una liberación temporizada. Antibloqueo usa otro
criterio de desaceleración y un tiempo de liberación; durante esa intervención no ejecuta el paso
PID y el integral queda congelado.

## 4. Humo, ensayos y repeticiones

### Qué significa «ensayo de humo» y qué representa la primera figura enviada

Es una comprobación inicial de integración: comunicación, sensor, captura, orden del servo y
lazo funcionando con una configuración conocida. No produce humo ni pretende elegir la mejor
sintonía. La imagen enviada como `Figure_1.png`, con identificador `5afccd90`, corresponde a
[este ensayo histórico](../../datos/identificacion_acrilico_20_40/control/historico/20261201/humo/PID_humo_m35_20261201_225935_704052_5afccd90.json).
No confundir esa numeración de ventana con la figura 1 del artículo actual, que es la maqueta.
El humo posterior con el disco ajustado quedó como `587cb71b`; no demuestra por sí solo que se
eliminaran todas las irregularidades mecánicas o de medida.

### Cuántas pruebas hay en un ensayo

Un ensayo individual es una maniobra de aceleración y frenado que deja una captura. Una variante
es un juego de parámetros. Una repetición vuelve a medir esa variante. Una campaña reúne muchas
capturas. Cinco variantes por tres repeticiones son quince ensayos de sintonía; un comando
`--estudio` puede coordinarlos, pero cada comando individual de perturbación/antibloqueo hace uno.
El estudio histórico tenía dos por variante; después se decidió tres. No mezclar esos recuentos.

### Qué se espera de cada medición

Se busca registro completo, parámetros correctos, referencia realizable y respuesta coherente con
el signo del error. Después se compara desempeño y variabilidad. No se espera coincidencia
perfecta ni un número de IAE inventado de antemano. La simulación predice bajo su modelo;
las pruebas automatizadas comprueban software; solo las capturas físicas demuestran lo medido
por el banco. El asistente revisó registros; el operador ejecutó los ensayos físicos.

## 5. Gráficas, error y anomalías

### Por qué azul y naranja son iguales al principio

Antes de actuar la rampa, `controlar_pid` asigna la referencia a la medida y u=0. La igualdad en
ese tramo es intencional. El salto del ángulo desde liberado alrededor de 0,3 s ayuda a ubicar el
inicio de actuación. Para decidir si un salto es anterior o posterior, usar el CSV y sus tiempos,
no «los primeros segundos» de forma imprecisa. Las irregularidades no estaban limitadas a una
única figura, pero su causa no se identificó por mirar la curva.

### Qué significan las métricas

| Indicador | Interpretación |
|---|---|
| IAE | Acumulación del error absoluto por tiempo, RPM·s; menor es menos error acumulado en el tramo |
| RMSE | Error cuadrático medio en RPM; penaliza más los desvíos grandes |
| Sesgo | Error medio firmado; negativo significa disco más lento que la referencia |
| Cruces | Cambios de signo fuera de la banda de ruido, no todos los cruces visuales |
| Saturación | Porcentaje con la bandera de salida limitada; no mide toda la severidad del roce |
| Variabilidad | Desviación estándar entre repeticiones; no es un intervalo de confianza por sí sola |

El intervalo va desde primera acción positiva PID (o cambio de ángulo LA) hasta primer cero o fin
de referencia. Velocidad inicial e intervalo pueden diferir. Menor IAE con un frenado más corto
no demuestra por sí solo mejor sintonía. [Métricas y código](../../herramientas/metricas_control.py).

### Por qué saltos de RPM no prueban un fallo del PID

Pueden intervenir movimiento real, contacto, alimentación, pulsos rechazados o estimación óptica.
Sin una medición independiente no se identifica una causa única. En el primer ensayo del nuevo
+2° hubo un error de −530 RPM a 0,522 s, antes de aplicar el offset a 1,302 s: no lo causó esa
perturbación. El PID liberó dos muestras ante esa caída; tampoco era antibloqueo porque estaba
deshabilitado. Revisar `.serial.txt`, JSON y CSV antes de cambiar código.

### NaN, cero y error serial son cosas distintas

NaN marca lectura inválida; no se sustituye por un valor inventado. Un cero por ausencia de pulsos
es el criterio de parada del sensor y termina el intervalo de métricas; no es una medición exacta
del instante de detención mecánica. Una línea serial inválida o muestras perdidas comprometen
la integridad del registro de otra manera. En varios lotes los NaN ocurrieron después del primer
cero y no entran en el seguimiento evaluado: se declaran y conservan, no se ocultan.

La desaceleración máxima general calculada por `met.antibloqueo` puede incluir el salto a cero por
timeout y muestras posteriores al fin de la rampa. Para justificar un disparo se reconstruye su
ventana concreta de lecturas válidas, no se usa sin más ese máximo como desaceleración física.

### Por qué el ángulo puede caer a 90°

Puede ser una orden normal del PID (u=0), la lógica de lectura inválida o parada, una condición
de error, o antibloqueo. Para atribuirlo al extra se comprueba `antibloqueo=1` y el contexto.
`freno_deg` es una orden: no tenemos sensor de posición del servo que pruebe movimiento instantáneo.
Un aumento de las RPM medidas tras soltar tampoco demuestra que el controlador aportó energía.

## 6. Periodos de muestreo

### Por qué probamos 20 y 40 ms con las mismas ganancias

§4.2 pide comparar configuraciones de muestreo. Cambiando solo Ts se estudia el efecto del periodo,
con las mismas ganancias continuas y la discretización que usa ese Ts. El integral incluye
Ki*Ts; no se limita a saltar filas del CSV. El perfil de la placa configura el periodo real y el
JSON/serial permiten verificarlo. No reoptimizar cada sintonía al mismo tiempo evita mezclar efectos.

### Por qué menor error a 40 ms no prueba que sea mejor

En tres por periodo, IAE pasó de 248±64 a 225±24 RPM·s y RMSE de 103,5±18,0 a 92,1±8,5 RPM.
Pero 40 ms puede representar menos picos breves, cambian las RPM iniciales y hay pocas
repeticiones. No se comprobó superioridad en todas las velocidades ni se hizo una prueba de
significancia. Ambos modelos locales tienen polos dentro del círculo unidad; eso no garantiza
estabilidad real bajo cualquier saturación/ruido. Se mantuvo 20 ms para la configuración final
ya comparada a dos niveles. Menor error **registrado** es el resultado descriptivo correcto.

## 7. Regiones de operación

### Por qué ganancias diferentes y de dónde sale la región alta

La dinámica identificada cambia con la velocidad. El modo ensayado conserva BASE en baja y usa
Kp≈0,012004731, Ki≈0,001088042 y Kd=0 en alta. Se aplica la regla de diseño al borde superior de
la banda de sensibilidad de tau alto (unos 81 ms), no solo al valor rápido mal resuelto de 36 ms.
El juego alto no fue obtenido por una búsqueda experimental que demostrara su optimalidad.

Que la planta sea más rápida puede permitir una corrección mayor en el modelo local, pero no
obliga a que una ganancia mayor sea mejor con ruido y conmutaciones. En este caso se estudió y
no se adoptó como configuración final. [Reglas derivadas](../../herramientas/derivados_modelo.py).

### Cómo cambia y qué pasa con la memoria del integral

`actualizar_region` elige inicialmente alta por encima de 1380,3 RPM. Una vez alta, cambia a baja
por debajo de 1311,3; una vez baja, vuelve a alta al llegar a 1449,3. La banda de ±5 % es histéresis
para no conmutar por cada fluctuación pequeña. No es una banda que prohíba más de una transición.
Se conserva el integral ya acumulado y cambia el peso de las nuevas muestras; no se reescribe
el pasado. El proporcional sí puede saltar al cambiar Kp ante un error no nulo.

### Qué demostraron las tres pruebas

Hubo 5/3/1 conmutaciones coherentes con los umbrales. IAE subió de 248 a 268 RPM·s; RMSE
bajó levemente de 103,5 a 102,2 RPM; saturación subió de 0,8 % a 7,1 %. Casi toda esa saturación
fue hacia liberación, no hacia freno máximo. El patrón es compatible con mayor sensibilidad a
fluctuaciones y conmutaciones, sin demostrar una causa física única o inestabilidad matemática.
Se demostraron dos juegos y comparación; no se demostró ventaja uniforme. Las referencias
fueron anteriores, sin alternar modos, lo que limita la atribución causal.

## 8. Perturbaciones

### Qué es una perturbación en este experimento

Es un cambio que altera la respuesta y que el PI no incorpora como orden propia en su cálculo.
El módulo suma grados al ángulo **después** de calcular el PID. No hace falta un segundo actuador
para esa perturbación de mando; no equivale a medir un par externo ni a demostrar que toda la
planta física se comporta igual ante cualquier contacto. Un cambio mecánico independiente sería
otro experimento. El objetivo es observar compensación y recuperación, no hacer que la gráfica
quede mejor por añadir roce.

### Por qué no basta decir «el PID debería disminuir el freno»

Debe corregir en ese sentido si el disco va por debajo de la referencia, y el término proporcional
lo hace. Sin embargo, el total incluye anticipación e integral. Si sigue siendo positivo, se añade
el offset; al liberar completamente, el offset deja de aplicarse. Si el PID pide 133° y el módulo
suma +3°, el servo recibe 136°, no 133°. Reducir la orden no siempre elimina suficiente roce.
La planta no puede acelerar el disco para recuperar energía perdida; soltar antes puede permitir
que la rampa descendente lo alcance. No basta esa limitación para descartar una sintonía insuficiente.

### Por qué probamos +2°, +3° y exploramos +5°

Las amplitudes son decisiones del ensayo, no requisitos numéricos del enunciado. Se buscó un
cambio registrable dentro del mapa identificado. +5° con máximo 155° daría 160°, fuera de 159°;
en la exploración se bajó el máximo a 154°, cambiando también el perfil, así que no era una
comparación equivalente con los anteriores. El roce mínimo con offset mayor dificulta compensar
sin liberar. Esto no prueba imposibilidad absoluta: una liberación intermitente puede reducir el
frenado medio, según la dinámica real.

Por petición expresa se eliminaron del árbol los primeros lotes de +2° y +5°. No alimentan las
tablas actuales ni se recuperan cifras de memoria para presentarlas como evidencia disponible.
Después se midieron tres +3° y tres **nuevos** +2° en lotes separados, conservados completos.
No se identifica +2° como amplitud óptima por ser más favorable que +3°.

### Qué muestran los lotes publicados

| Amplitud, tres repeticiones | IAE (RPM·s) | RMSE (RPM) | RPM iniciales |
|---|---:|---:|---:|
| Sin perturbación, referencias anteriores | 248±64 | 103,5±18,0 | 1973±118 |
| +2°, repetición nueva | 311±52 | 143,0±10,2 | 1805±135 |
| +3° | 367±22 | 159,1±18,3 | 1911±97 |

Con +2° hay menor error registrado que con +3°, pero ambos se apartan más que las referencias.
Difieren velocidades iniciales y orden temporal, y la amplitud se seleccionó tras observar
resultados. La comparación es descriptiva. En +2° la orden total media subió en el ensayo 2 y
bajó en 1 y 3: no decir que «el PID bajó su orden en los tres»; el total no aísla la corrección PI.

### Qué significa realmente el tiempo de recuperación del JSON

Se calcula el error medio en los 0,5 s anteriores, y después se busca el primer retorno durante
cinco muestras a una banda `|e-e_previo| < 2*sigma_rel*referencia`, tras salir de ella. No exige
permanecer dentro hasta el final ni volver a error cero. En el segundo +2° retornó a los 0,04 s y
el 95,6 % de las muestras posteriores estuvo en esa banda, pero e_previo era −118,1 RPM.
Recuperar ese nivel no significa recuperar bien la rampa. En los otros casos hubo nuevas salidas
importantes. Se concluye compensación parcial, sin recuperación robusta del seguimiento.

Informes completos: [+2°](../../datos/identificacion_acrilico_20_40/control/lotes/perturbacion2_repeticion_20261202/resultados.md)
y [+3°](../../datos/identificacion_acrilico_20_40/control/lotes/perturbacion3_20261202/resultados.md).

## 9. Antibloqueo simplificado

### Quién detecta, quién actúa y quién causa la caída

El sensor mide velocidad; el algoritmo evalúa la caída; el servo responde soltando la zapata si
se supera el umbral. El antibloqueo no debe generar el frenado anormal que busca detectar.
Tampoco debe activarse por toda disminución: durante un frenado normal la velocidad baja.
No necesita que el disco esté ya detenido ni que se lo toque con la mano.

El PID normal puede apretar el freno para seguir una rampa. Si el extra interviene, hace lo
contrario de «frenar más abruptamente»: suspende temporalmente esa acción para liberar.

### Qué criterio implementa el código

`antibloqueo_libera`, en [aplicacion.c](../../firmware/src/aplicacion.c), usa seis lecturas válidas
para estimar desaceleración en cinco intervalos. En unidades consistentes (también puede
explicarse en RPM y RPM/s) dispara cuando:

```text
(RPM[k-5] - RPM[k]) / (tiempo[k] - tiempo[k-5])
    > c + b*RPM[k] + D(angulo_previo) + k_ab*RPM[k]
```

El término previsto reúne fricción del eje y freno ordenado; el margen k_ab*RPM crece con la
velocidad porque el ruido relativo medido escala con ella. La regla es
`k_ab = 3*sqrt(2)*sigma_rel/(5*Ts)`, con sigma_rel≈0,062534, Ts=0,02 s y k_ab≈2,6531 s⁻¹.
Es un margen justificado por ese modelo de ruido, no una garantía de probabilidad de falsas alarmas.
La desaceleración aparente puede venir de dinámica no modelada, ruido o problemas de pulsos;
el criterio no distingue por sí solo cuál ocurrió.

### Qué hace después de disparar

Ordena freno a 90° y u=0; no ejecuta el paso PID ni acumula integral durante la intervención.
La liberación configurada es 143,333 ms, obtenida de dos viajes nominales sin carga entre 90° y
133°. A Ts=20 ms, los registros muestran ocho muestras y reanudación unos 160 ms después.
No es una medición de posición o tiempo real del servo. Después exige seis lecturas nuevas
para volver a evaluar. Si el disco deja de dar pulsos actúa también la parada independiente,
que puede liberar sin que `antibloqueo` sea 1.

### Por qué no se activó el primer ensayo rápido y parecía frenar abruptamente

Se usaron motor 25 %, rampa 2500 RPM/s y máximo 159°: era el PID pidiendo un frenado mucho
más fuerte, no una intervención del antibloqueo. La bandera fue cero. En la reconstrucción de
ventanas válidas anterior al fin de referencia, el caso más cercano dio aproximadamente
3712 RPM/s frente a 4257 RPM/s de umbral. No bastó frenar fuerte: faltó superar lo previsto
más el margen. El ensayo está conservado en `antibloqueo_20261202`.

Se revisaron referencias anteriores a 600 RPM/s con caídas medidas que superarían el criterio.
Eso justificó volver al perfil habitual (35 %, 600 RPM/s, máximo 155°), sin bajar el umbral,
agregar hardware ni provocar el descenso con la mano. Una reproducción retrospectiva del
criterio no predice exactamente las activaciones futuras, porque la liberación cambia la trayectoria.
La selección de escenario se declara como limitación, no se oculta el primer resultado sin disparo.

### Qué se necesitó para demostrarlo y qué se observó

Se necesitó un escenario donde apareciera una caída medida por encima del umbral, y verificar la
respuesta completa. En el primer activado de la campaña habitual (`6f0346ac`), a 1,482 s desde
el corte se estimaron 3621,5 RPM/s frente a umbral 3025,4. Se registraron `antibloqueo=1`,
90° y u=0 durante ocho muestras, y luego el PID reanudó. Eso distingue la intervención de una
liberación normal. En las otras dos capturas habilitadas se comprobó la misma secuencia.

No se exige ni se recomienda tocar el disco girando. Tampoco hace falta otro componente para
medir la desaceleración y ordenar esta liberación. Para atribuirla inequívocamente a un fenómeno
físico específico haría falta instrumentación o una perturbación independiente controlada que
permitiera separar ruido, dinámica y bloqueo; esa atribución no se logró aquí.

### Si funcionó, por qué no se afirma que mejoró el control

| Tres capturas por modo | IAE (RPM·s) | RMSE (RPM) | RPM iniciales | Activaciones |
|---|---:|---:|---:|---:|
| Desactivado | 189,7±3,7 | 81,9±5,0 | 1929±55 | 0 en cada una |
| Activado | 209,2±8,8 | 93,9±6,0 | 1895±105 | 1 en cada una |

Se verificaron disparo, liberación y reanudación. El IAE subió aproximadamente 10 % y el RMSE
15 %; no se demostró beneficio de seguimiento. El tiempo al primer cero bajó de 3,19 a 3,03 s,
con RPM iniciales distintas, y no prueba mejor ABS. Son dos preguntas distintas: «¿ejecuta la
función prevista?» y «¿mejora este desempeño?». Respondimos sí a la primera y no demostramos
lo segundo. La evaluación del extra corresponde al profesor.

[Informe de las seis capturas](../../datos/identificacion_acrilico_20_40/control/lotes/antibloqueo_rampa600_20261202/resultados.md).

## 10. Dudas de ejecución y evidencia

### El USB detecta CP2102, pero no aparece puerto

El mensaje con identificador 10c4:ea60 demuestra detección USB del puente, no necesariamente
que exista un dispositivo serie accesible. Comprobar `/dev/ttyUSB*`, `/dev/ttyACM*` y
`/dev/serial/by-id/`, el registro de conexión del controlador y si otro programa ocupa el puerto.
Solo después indicar el puerto real con `-p`. No atribuir el problema a permisos, cable o servicio
sin evidencia. El mensaje `i2c_hid_acpi ... ELAN` pertenece a otro dispositivo y por sí solo no
explica el estado del CP2102. [Instalación y ejecución](../03_ejecucion.md).

### Qué capturas pasar y cuándo revisar el código

La figura permite una primera lectura, pero para decidir sirven el CSV, JSON y `.serial.txt`
de esa captura. El JSON documenta perfil/configuración, integridad y métricas; el serial muestra
lo recibido. No hace falta pegar todas las ventanas si los archivos están disponibles y se puede
identificar el lote/ensayo. Un cambio de física, parámetros o ruido es una hipótesis hasta contrastarla.
Si se acredita un fallo de código: prueba que falle, corrección, `python banco.py pruebas` en verde,
`python banco.py compilar`, y reflasheo si cambió firmware. Cambios de informes no exigen reflashear.

### Cómo se organizan los datos y qué no se mezcla

La identificación vive en sus grupos de caída libre, escalones, validación y modelo. El histórico
está separado de lotes nuevos; las intervenciones manuales están apartadas. Las campañas actuales
se agrupan en `control/lotes/<lote>/`, con sintonía por variante, comparación por condición y
extras en sus directorios. Los JSON y planes indican el perfil real, no solo el nombre de carpeta.
`datos/inventario_organizacion.csv` conserva la trazabilidad de los originales reorganizados.

No borrar intentos porque salieron peor. Una exclusión debe tener motivo y quedar documentada;
las eliminaciones expresamente solicitadas en la conversación no autorizan borrar lotes posteriores.
Las tablas actuales se basan en las capturas conservadas y no incorporan exploraciones eliminadas
como si siguieran presentes. El lote de defensa debe ser independiente para no mezclar una
exhibición con las repeticiones publicadas.

### Qué automatizan realmente los comandos

`banco.py pid` coordina el barrido y los ensayos de identificación con confirmaciones del operador;
`banco.py modelo` ajusta con MATLAB/Octave. `banco.py control` ejecuta PID o sus campañas y
`--listar` consulta cobertura. Los casos A–F son sensibilidad; no son lo mismo que la sintonía ni
la comparación final. Un cero en A–F dentro de un lote acotado no significa que toda la entrega
carezca de pruebas.

`banco.py predecir` usa un modelo fijo en otro ensayo LA. La validación media de cuatro capturas
cerca del 9 % y la predicción nueva de un ensayo al 6,8 % son conjuntos distintos, no cifras
intercambiables. La segunda produjo RMSE 123,7 RPM, parada medida 3,30 s y modelo 3,08 s.
Recalcular la misma predicción no crea una nueva medición independiente.

### Qué queda para terminar la entrega

Los lotes previstos de extras están completos y analizados; eso no sustituye la demostración en
vivo ni garantiza todos los puntos. El artículo está en cuatro páginas. La foto ya está incorporada,
pero faltan confirmaciones del grupo sobre materiales/medidas, protecciones y contexto del montaje.
Quedan además defensa, acceso del profesor, convención del nombre del repositorio e integración
con etiqueta final conforme a §5. El mismo PWM no aseguró equivalencia inicial estricta: esa
limitación permanece declarada; no se resuelve solo redactando este documento.
