# Antibloqueo a 600 RPM/s: revisión parcial (3/3 activado, 2/3 desactivado)

Fuente: captura `mejoras/ab/PID_ab_m35_20261202_115233_642753_6f0346ac` (CSV, JSON, PNG y serial originales).

## Integridad y parámetros

243 muestras producidas, enviadas y recibidas, sin vencimientos perdidos ni líneas inválidas. Las filas numéricas del serial son idénticas al CSV; perfil y mejoras coinciden con `plan_antibloqueo.json`. Periodo efectivo 19,993–20,280 ms, 51 pulsos rechazados (no son filas perdidas). Cierre `disco_detenido`, STOP y estado final con motor 0 y servo liberado a 90°.

Hay cinco lecturas RPM NaN a 3,742–3,822 s, después del primer cero a 3,542 s y fuera del intervalo de seguimiento evaluado. Se conservan; no se interpolan ni invalidan las métricas anteriores al primer cero.

## Disparo verificado

Una activación, a 1,481835 s desde el corte del motor (inicio de rampa a 0,301827 s). Se reprodujo el criterio del firmware con seis lecturas válidas y el ángulo anterior:

- Velocidad de 1363,760 RPM a 1001,586 RPM en 100,007 ms: desaceleración estimada 3621,5 RPM/s.
- Ángulo previo 133,762°, D prevista 191,8 RPM/s; umbral total c + b*omega + D + k*omega = 3025,4 RPM/s.
- El exceso es 596,1 RPM/s: el disparo concuerda con el algoritmo y los parámetros recibidos.
- Ocho muestras con `antibloqueo=1`, `control_norm=0` y `freno_deg=90`.
- La bandera vuelve a cero a 1,641828 s: liberación observada en el registro durante 159,993 ms, compatible con 143,333 ms configurados y cuantización a 20 ms.
- Reanuda el PID con velocidad válida 1098,881 RPM, orden 135,815° y acción normalizada 0,125506.

Se verifica la orden de liberación y la reanudación; no se mide la posición real del servo ni deslizamiento vehicular. La caída medida puede incluir ruido o dinámica no modelada: el disparo no demuestra bloqueo mecánico.

## Seguimiento y continuación

Métricas recalculadas con `metricas_control.py`: IAE 219,0 RPM·s; RMSE 96,8 RPM; sesgo −46,1 RPM; RPM inicial de rampa 2015,9; tiempo al primer cero desde rampa 3,24 s; saturación 0 %. No se atribuye una mejora al antibloqueo con una sola captura y sin controles nuevos. La métrica general de desaceleración máxima del JSON no sustituye el cálculo de la ventana que disparó el detector.

La primera captura cumple lo esperado para probar el disparo y permite continuar el orden del plan: ab (hecho), ab_no, ab_no, ab, ab, ab_no. Ya se verificaron los dos controles siguientes del orden previsto. Tras la revisión de las dos capturas nuevas quedan tres activados y dos desactivados válidos; solo falta un control desactivado con idéntico perfil. Se conservan también el ensayo rápido sin activación y los lotes de perturbación; no se cambió código, umbral ni ganancias.


## Primeros dos controles sin antibloqueo

Capturas `abfc6f42` y `2a74e26d`, en `individuales/ab_no/`: 230 y 229 muestras completas, sin pérdidas, líneas inválidas ni NaN. CSV idénticos a las filas numéricas de sus seriales; perfil y motor coinciden con el plan y con el ensayo activado. Mejoras desactivadas y columna `antibloqueo=0` en todas las filas. No hay liberaciones con u=0 dentro del tramo de seguimiento evaluado. Ambos cierran con motor apagado y freno a 90°. Periodo efectivo conjunto 19,993–20,384 ms; pulsos rechazados 22 y 26.

| Condición y captura | RPM inicial | IAE (RPM·s) | RMSE (RPM) | Sesgo (RPM) | Tiempo al primer cero (s) |
|---|---:|---:|---:|---:|---:|
| Activado, `6f0346ac` | 2015,9 | 219,0 | 96,8 | −46,1 | 3,24 |
| Desactivado, `abfc6f42` | 1946,9 | 194,0 | 82,3 | −30,3 | 3,26 |
| Desactivado, `2a74e26d` | 1972,8 | 187,4 | 86,7 | −38,3 | 3,26 |

Por ahora ambos controles tienen menor IAE y RMSE que la única captura activada. No se demuestra una mejora del seguimiento al activar: cantidades distintas, condiciones iniciales diferentes y variación entre ensayos. El disparo verificado en el activado sigue siendo evidencia funcional; su utilidad se analizará cuando estén las tres repeticiones de cada condición. No se cambian parámetros para favorecer ningún resultado.

Orden completado: `ab, ab_no, ab_no`. Siguiente: `ab, ab, ab_no`; quedan tres capturas. Cada comando inicia solo un ensayo. Las métricas de ambos controles se recalcularon con `metricas_control.py` y coinciden con sus JSON.


## Tres activados completos; falta el último control

Las nuevas capturas `8f11de58` y `c3900ffe` tienen 213 y 227 filas completas, sin pérdidas ni líneas inválidas. CSV idénticos a las filas numéricas del serial, perfil y mejora coincidentes con el plan; métricas recalculadas coincidentes con JSON. La segunda contiene cinco lecturas RPM NaN a 3,422–3,502 s, después del primer cero y fuera del intervalo evaluado. La primera no contiene NaN. Ambas cierran con motor apagado y servo a 90°; periodos efectivos 19,993–20,272 ms y 19,993–20,273 ms.

| Captura activada | Disparo desde corte (s) | Desaceleración al disparar (RPM/s) | Umbral (RPM/s) | Liberación registrada (ms) | IAE (RPM·s) | RMSE (RPM) |
|---|---:|---:|---:|---:|---:|---:|
| `6f0346ac` | 1,482 | 3621,5 | 3025,4 | 159,993 | 219,0 | 96,8 |
| `8f11de58` | 2,222 | 2229,6 | 2052,4 | 160,000 | 206,7 | 87,0 |
| `c3900ffe` | 0,582 | 4923,1 | 4195,4 | 160,000 | 201,9 | 98,0 |

Cada captura tiene exactamente una activación. Se reconstruyó cada ventana de disparo con seis lecturas válidas y el ángulo previo; en todas se supera el límite. Ocho muestras de bandera activa con u=0 y ángulo 90°, seguidas de reanudación del PID con velocidad válida. Las dos nuevas reanudan a 2,381824 s y 0,741817 s, con órdenes 138,119° y 135,283° respectivamente. Esto verifica consistencia del detector, orden de liberación y reanudación; no determina si la caída original fue física o de medición ni demuestra bloqueo de una rueda.

Activado, n=3, media ± desviación estándar muestral: IAE 209,2 ± 8,8 RPM·s; RMSE 93,9 ± 6,0 RPM; RPM inicial 1895 ± 105; tiempo al primer cero desde rampa 3,03 ± 0,18 s; saturación 0 % y activaciones 1 en cada ensayo. La desaceleración máxima general del JSON puede abarcar lecturas posteriores al fin de rampa y no sustituye la ventana concreta que causó la activación.

La comparación de desempeño sigue pendiente del tercer control desactivado; no se concluye superioridad con 3 frente a 2 capturas. Orden completado: `ab, ab_no, ab_no, ab, ab`. Último pendiente: `ab_no`, manteniendo perfil, motor y ganancias.
