# Primera captura de antibloqueo: revisión y cambio de escenario

Fuente: `mejoras/ab/PID_ab_m25_20261202_111919_529391_e1b2261f` (CSV, JSON y serial originales conservados).

Registro completo, 127 muestras producidas/enviadas; cero vencimientos perdidos; cierre `disco_detenido`, motor 0 y freno liberado a 90°. Columna `antibloqueo` siempre cero: no demuestra liberación por el detector. Se pausa el resto del protocolo rápido. Hay 14 lecturas RPM NaN entre 0,882 y 1,502 s, posteriores al fin de rampa (0,702 s); se conservan y no se usaron para reconstruir las 15 evaluaciones válidas del detector. Las filas numéricas del serial coinciden con el CSV y el perfil recibido coincide con el plan.

Se reprodujo sobre las lecturas válidas, desde seis muestras a partir del inicio PID hasta antes de referencia nula, el criterio del firmware: desaceleración entre cinco intervalos frente a c + b*omega + D(angulo anterior) + k*omega. Ninguna de las 15 evaluaciones supera el límite. El caso más cercano ocurre a 0,641827 s: 3712,4 RPM/s frente a 4256,6 RPM/s, margen −544,2 RPM/s. No se atribuye a una avería ni se modifica el umbral.

La métrica general `desaceleracion_max` del JSON no equivale necesariamente al máximo evaluado por el detector: el cálculo de esa métrica también recorre muestras posteriores al fin de la rampa y puede incluir la transición a cero por timeout. Para explicar el disparo se usaron únicamente las ventanas en que el detector evalúa velocidades válidas antes de referencia nula.

Las tres referencias TS20 sin mejoras, motor 35 %, rampa 600 RPM/s y máximo 155°, sí contienen superaciones candidatas: 5, 3 y 2 ventanas respectivamente. Es un análisis retrospectivo del criterio sobre datos medidos, no una simulación de nuevas trayectorias ni activaciones físicas observadas. Justifica probar el escenario conocido con antibloqueo en un lote independiente `antibloqueo_rampa600_20261202`, sin reducir k ni tocar el disco. La intervención cambiará la trayectoria y no se garantiza activación. Una activación tampoco identifica por sí sola bloqueo físico frente a ruido.
