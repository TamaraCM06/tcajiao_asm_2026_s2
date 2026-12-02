# Perturbación de actuador +3°: tres repeticiones

Fuente: CSV, JSON y registros seriales de `mejoras/pert3/`; referencias y SHA256 en `plan_perturbacion.json`. Métricas recalculadas con `herramientas/metricas_control.py` y sigma relativo medido = 0,0625340. Promedios ± desviación estándar muestral (n = 3).

## Capturas y respuesta

| Ensayo | RPM inicial | IAE (RPM·s) | RMSE (RPM) | Sesgo (RPM) | Máximo absoluto posterior (RPM) | Primer retorno a banda (s) |
|---|---:|---:|---:|---:|---:|---:|
| [1: 6a74ea2b](mejoras/pert3/PID_pert3_m35_20261202_094700_926677_6a74ea2b.json) | 1806.2 | 357.4 | 174.1 | -136.0 | 293.5 | 0.42 |
| [2: 3d33a46d](mejoras/pert3/PID_pert3_m35_20261202_094740_242586_3d33a46d.json) | 1930.5 | 351.3 | 138.7 | -104.9 | 256.5 | 0.14 |
| [3: 67265dd1](mejoras/pert3/PID_pert3_m35_20261202_094818_754203_67265dd1.json) | 1997.1 | 392.0 | 164.4 | -127.8 | 470.3 | 0.48 |

Las tres capturas son completas: 190, 234 y 229 filas; CSV idéntico a las filas numéricas del serial, sin vencimientos perdidos ni líneas inválidas. El periodo efectivo abarca 19,993–20,298 ms. Cierre `disco_detenido`, motor 0 y servo liberado a 90° en los tres registros. Pulsos rechazados: 36, 26 y 30; esto no equivale a filas perdidas.

No hay NaN en el intervalo evaluado. Los ensayos 2 y 3 tienen cinco lecturas RPM NaN cada uno, después del primer cero: 3,562–3,642 s y 3,462–3,542 s respectivamente. Se conservan; no afectan las métricas hasta el primer cero ni se rellenan. El primer cero es el criterio del sensor por timeout, no una medición exacta del instante mecánico de parada.

Ganancias, modelo y perfil coinciden con el plan: Kp = 0,00347449, Ki = 0,000209939, Kd = 0; motor 35 %, Ts = 20 ms, rampa 600 RPM/s, máximo PID 155°. No hay regiones ni antibloqueo. El offset registrado es +3° desde aproximadamente 1,302 s, un segundo después del inicio de la rampa. Máximos ordenados observados: 140,319°, 141,056° y 140,353°, por debajo del límite total previsto de 158°.

## Comparación con referencias sin perturbación

| Condición | RPM inicial | IAE (RPM·s) | RMSE (RPM) | Sesgo (RPM) | Tiempo al primer cero desde rampa (s) | Saturación PID (%) |
|---|---:|---:|---:|---:|---:|---:|
| Sin perturbación | 1973 ± 118 | 248.0 ± 64.4 | 103.5 ± 18.0 | -5.0 ± 10.7 | 3.23 ± 0.28 | 0.8 ± 0.7 |
| +3° | 1911 ± 97 | 366.9 ± 21.9 | 159.1 ± 18.3 | -122.9 ± 16.1 | 2.78 ± 0.28 | 0.0 ± 0.0 |

Las referencias anteriores, verificadas por SHA256, no se alternaron con los ensayos perturbados. Las RPM iniciales son distintas y ya había errores antes del escalón: error medio previo de −32,0, −20,5 y −75,1 RPM. La comparación es descriptiva; no atribuye toda la diferencia exclusivamente al offset. El IAE medio sube aproximadamente 48 % y el RMSE 54 %. El menor tiempo al primer cero acompaña un exceso de desaceleración y no demuestra mejor seguimiento.

## Interpretación

El PID sí reduce su orden: el promedio de `control_norm` en los 0,5 s previos pasa de 0,148 / 0,147 / 0,127 a 0,117 / 0,138 / 0,121 en el tramo posterior. Estos promedios cubren velocidades e intervalos distintos; muestran la orden observada, no una estimación causal aislada. A los 2,002 s del primer ensayo, por ejemplo, se miden 502 RPM frente a 786 RPM de referencia: la anticipación es 0,191, la contribución proporcional es −0,103 y la salida total registrada 0,0845. La corrección tiene el signo adecuado, pero sigue solicitando freno.

No hubo liberaciones completas dentro del intervalo posterior evaluado. Por eso el módulo mantiene los +3° mientras el PID reduce su propia orden. En el ejemplo anterior, el ángulo PID antes del offset es aproximadamente 134,124° y el ordenado es 137,124°. Saturación 0 % no significa que el roce adicional haya desaparecido. El registro demuestra compensación parcial con esta sintonía, sin demostrar una avería física ni un fallo de código.

Los retornos a banda de 0,42 / 0,14 / 0,48 s cumplen la definición de cinco muestras consecutivas respecto al error medio previo, con banda ±2·sigma_rel·referencia. Después vuelven a salir: se cuentan 45 / 69 / 41 muestras fuera de esa banda tras el primer retorno y antes del fin evaluado. No hubo recuperación sostenida hasta el final. Al primer cero la referencia todavía es 330,2 / 130,5 / 269,1 RPM.

La perturbación reproducible está implementada y medida con tres repeticiones; el rechazo sostenido no quedó demostrado. Para estudiar una mejora de rechazo haría falta un protocolo independiente con otras ganancias o estrategia y su comparación, conservando este lote. No se modificó firmware ni se seleccionaron ganancias nuevas a partir de estas tres capturas.
