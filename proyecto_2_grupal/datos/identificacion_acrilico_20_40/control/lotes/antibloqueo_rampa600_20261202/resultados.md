# Antibloqueo simplificado: comparación completa (3/3 por modo)

Fuentes: CSV, JSON, PNG y seriales originales de `mejoras/ab/` e `individuales/ab_no/`, con perfil y orden de ejecución en `plan_antibloqueo.json`. Se conserva también el ensayo rápido inicial sin activación en el lote `antibloqueo_20261202`; no se mezcla en esta comparación.

## Condiciones e integridad

Motor 35 %, rampa 600 RPM/s, Ts 20 ms, máximo PID 155°, Kp 0,00347449, Ki 0,000209939 y Kd 0, idénticos en ambos modos. Sin regiones, perturbación ni intervención manual. El activado usa k = 2,65309356 s⁻¹, n = 5 y liberación configurada 143,333 ms. Orden registrado: ab, ab_no, ab_no, ab, ab, ab_no.

Las seis capturas son completas: 1362 filas en total, idénticas a sus filas numéricas en los seriales, sin líneas inválidas ni vencimientos perdidos. Todas coinciden con el perfil y las mejoras del plan; las métricas se recalcularon con `herramientas/metricas_control.py` (sigma relativo medido 0,0625340) y coinciden con los JSON. Cierres con motor apagado y servo ordenado a 90°. Periodo efectivo conjunto 19,993–20,387 ms.

Los activados 1 y 3 tienen cinco lecturas RPM NaN cada uno, después del primer cero y fuera del intervalo de seguimiento evaluado. El activado 2 y los tres controles no tienen NaN. Se conservan, sin rellenar ni interpolar.

## Resultados individuales

| Modo / captura | Filas | RPM inicial | IAE (RPM·s) | RMSE (RPM) | Sesgo (RPM) | Tiempo al primer cero (s) | Activaciones |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Activado / 6f0346ac](mejoras/ab/PID_ab_m35_20261202_115233_642753_6f0346ac.json) | 243 | 2015.9 | 219.0 | 96.8 | -46.1 | 3.24 | 1 |
| [Activado / 8f11de58](mejoras/ab/PID_ab_m35_20261202_125150_665393_8f11de58.json) | 213 | 1831.2 | 206.7 | 87.0 | 20.1 | 2.92 | 1 |
| [Activado / c3900ffe](mejoras/ab/PID_ab_m35_20261202_125221_232701_c3900ffe.json) | 227 | 1837.8 | 201.9 | 98.0 | 15.1 | 2.94 | 1 |
| [Desactivado / abfc6f42](individuales/ab_no/PID_ab_no_m35_20261202_120006_909862_abfc6f42.json) | 230 | 1946.9 | 194.0 | 82.3 | -30.3 | 3.26 | 0 |
| [Desactivado / 2a74e26d](individuales/ab_no/PID_ab_no_m35_20261202_123551_719363_2a74e26d.json) | 229 | 1972.8 | 187.4 | 86.7 | -38.3 | 3.26 | 0 |
| [Desactivado / 7a3a5bb3](individuales/ab_no/PID_ab_no_m35_20261202_125729_836534_7a3a5bb3.json) | 220 | 1867.2 | 187.8 | 76.6 | 38.5 | 3.06 | 0 |

## Comparación resumida

| Modo (n = 3) | RPM inicial | IAE (RPM·s) | RMSE (RPM) | Sesgo (RPM) | Tiempo al primer cero (s) | Cruces |
|---|---:|---:|---:|---:|---:|---:|
| Desactivado | 1929 ± 55 | 189.7 ± 3.7 | 81.9 ± 5.0 | -10.0 ± 42.2 | 3.19 ± 0.12 | 0.7 ± 0.6 |
| Activado | 1895 ± 105 | 209.2 ± 8.8 | 93.9 ± 6.0 | -3.6 ± 36.8 | 3.03 ± 0.18 | 1.3 ± 0.6 |

Media ± desviación estándar muestral. Saturación PID 0 % en las seis capturas. Al activar, el IAE medio es aproximadamente 10 % mayor y el RMSE 15 % mayor. El tiempo al primer cero es menor, pero también cambian las RPM iniciales y la dispersión; no demuestra mejor frenado. No se concluye superioridad causal ni estadística con tres repeticiones.

## Disparos y liberación

| Captura | Instante desde corte (s) | Desaceleración (RPM/s) | Umbral (RPM/s) | Liberación registrada (ms) | Orden al reanudar (°) |
|---|---:|---:|---:|---:|---:|
| 6f0346ac | 1.482 | 3621.5 | 3025.4 | 159.993 | 135.815 |
| 8f11de58 | 2.222 | 2229.6 | 2052.4 | 160.000 | 138.119 |
| c3900ffe | 0.582 | 4923.1 | 4195.4 | 160.000 | 135.283 |

Los tres habilitados tienen una activación cada uno; los tres deshabilitados tienen bandera cero. Se reprodujo cada ventana de seis lecturas válidas y se comprobó desaceleración > c + b*omega + D(angulo anterior) + k*omega. Cada activación ordena 90° y u=0 durante ocho muestras, y después reanuda el PID con velocidad válida. Los aproximadamente 160 ms observados concuerdan con los 143,333 ms configurados y la cuantización de 20 ms. Son órdenes registradas, no medición de la posición física del servo.

La desaceleración máxima general de los JSON no representa necesariamente la ventana de disparo: también puede incluir el final de la rampa y la transición a cero por timeout. No se usa para afirmar que el antibloqueo redujo un máximo físico. El primer cero tampoco mide exactamente el instante mecánico de parada.

## Conclusión y límites

El detector ejecutó la liberación y reanudación previstas, con disparos coherentes con el umbral, en tres repeticiones. En esta comparación el seguimiento no mejoró al habilitarlo. La causa de las caídas medidas no se aisló: podrían incluir dinámica física no modelada y ruido del sensor. Por ello se presenta como antibloqueo simplificado, sin demostrar bloqueo mecánico ni deslizamiento rueda–vehículo.

La preparación del escenario a 600 RPM/s se basó en superaciones candidatas observadas retrospectivamente en referencias antiguas, después de que la prueba rápida no activara. Debe declararse esa selección; no se cambió k ni se descartaron capturas para favorecer activaciones. El nuevo lote incluye controles propios, siguiendo el orden previsto, pero las RPM iniciales no fueron restringidas previamente a una banda de equivalencia.

Se conserva la configuración PI fija para el seguimiento principal; no se adopta el antibloqueo como mejora de desempeño demostrada. El extra tiene implementación, evidencia y análisis, sujetos a demostración y evaluación del profesor. No se requieren más capturas para completar el protocolo de tres por modo ni cambios de firmware derivados de estos resultados.
