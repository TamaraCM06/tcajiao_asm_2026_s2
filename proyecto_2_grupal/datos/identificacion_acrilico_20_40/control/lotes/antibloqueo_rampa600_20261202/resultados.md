# Antibloqueo a 600 RPM/s: revisión parcial (1/3 activado, 0/3 desactivado)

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

La primera captura cumple lo esperado para probar el disparo y permite continuar el orden del plan: ab (hecho), ab_no, ab_no, ab, ab, ab_no. Faltan dos activados y tres controles desactivados con idéntico perfil. Se conservan también el ensayo rápido sin activación y los lotes de perturbación; no se cambió código, umbral ni ganancias.
