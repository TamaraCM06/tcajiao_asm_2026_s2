# Repetición de perturbación +2°: resultados completos (3/3)

CSV, JSON y registros seriales de las tres capturas contrastados con el plan. Métricas recalculadas con `herramientas/metricas_control.py`; sigma relativo medido = 0,0625340. Las referencias se verificaron por SHA256. Las capturas originales no se modificaron.

## Resultados individuales

| Ensayo | RPM inicial | IAE (RPM·s) | RMSE (RPM) | Error medio previo (RPM) | Máximo absoluto posterior (RPM) | Primer retorno a banda (s) |
|---|---:|---:|---:|---:|---:|---:|
| [1: 66ba084b](mejoras/pert2/PID_pert2_m35_20261202_101541_827347_66ba084b.json) | 1804.0 | 324.5 | 151.2 | -42.8 | 317.7 | 0.28 |
| [2: fca9ddb9](mejoras/pert2/PID_pert2_m35_20261202_101804_096114_fca9ddb9.json) | 1940.9 | 355.4 | 146.2 | -118.1 | 208.4 | 0.04 |
| [3: d52ce8b5](mejoras/pert2/PID_pert2_m35_20261202_101843_319492_d52ce8b5.json) | 1671.3 | 254.4 | 131.7 | -49.8 | 186.3 | 0.12 |

Las capturas contienen 197, 208 y 182 muestras; sin NaN, líneas inválidas ni vencimientos perdidos. Se verificó identidad entre las filas numéricas del serial y cada CSV. Periodo efectivo conjunto: 19,993–20,293 ms; pulsos rechazados: 40, 34 y 23 (no equivalen a filas perdidas). Todas cierran con `disco_detenido`, motor apagado y servo liberado a 90°.

Perfiles y mejoras coinciden con el plan. Offset registrado +2° desde aproximadamente 1,302 s, un segundo después del inicio de la rampa; 81, 91 y 65 muestras con offset. Máximos ordenados: 139,215°, 139,396° y 139,693°, dentro del límite total de 157°.

## Comparación descriptiva

| Condición (n = 3) | RPM inicial | IAE (RPM·s) | RMSE (RPM) | Sesgo (RPM) | Tiempo al primer cero desde rampa (s) |
|---|---:|---:|---:|---:|---:|
| Sin perturbación | 1973 ± 118 | 248.0 ± 64.4 | 103.5 ± 18.0 | -5.0 ± 10.7 | 3.23 ± 0.28 |
| +2° (nuevo lote) | 1805 ± 135 | 311.4 ± 51.8 | 143.0 ± 10.2 | -105.1 ± 7.6 | 2.58 ± 0.26 |
| +3° | 1911 ± 97 | 366.9 ± 21.9 | 159.1 ± 18.3 | -122.9 ± 16.1 | 2.78 ± 0.28 |

Media ± desviación estándar muestral. Frente al lote +3°, +2° tiene aproximadamente 15 % menos IAE y 10 % menos RMSE; frente a las referencias sin perturbación, tiene 26 % más IAE y 38 % más RMSE. Los modos no se alternaron en el tiempo, las RPM iniciales difieren y la amplitud +2° se volvió a ensayar después de observar +3°. No se demuestra superioridad estadística ni una amplitud óptima. Se incluyen los tres ensayos de cada lote sin descartar el primer +2° por su irregularidad previa.

## Respuesta y límites de la recuperación

El control mantiene una corrección en el sentido de disminuir el frenado cuando la velocidad está por debajo de la referencia. Sin embargo, la orden normalizada sigue positiva durante todo el tramo posterior evaluado de las tres capturas: el offset continúa aplicado. La orden media previa/posterior es 0,1445/0,1365; 0,1146/0,1339; 0,1469/0,1444. En el segundo ensayo la orden total media sube: no debe afirmarse que disminuyó en los tres. La anticipación depende de la velocidad y aumenta al bajar las RPM; estas medias no aíslan la acción correctora del PI ni el efecto causal de la perturbación.

El primer retorno durante cinco muestras ocurre a 0,28 / 0,04 / 0,12 s. Después vuelven a salir de la banda 42 / 2 / 34 muestras respectivamente. En el segundo ensayo el 95,6 % de las muestras posteriores está dentro de la banda respecto al error previo, pero ese error ya era −118,1 RPM: recuperar ese nivel no equivale a error cero. Sus dos salidas posteriores ocurren a 2,662 y 2,682 s; luego vuelve a entrar hasta el fin evaluado. En los otros dos ensayos la desviación persiste hasta el final.

El sesgo posterior es −131,7 / −129,8 / −113,2 RPM. Al primer cero por timeout, la referencia aún es 232,0 / 248,9 / 291,3 RPM. Este criterio del sensor no mide exactamente el instante mecánico de parada. Un menor tiempo al primer cero en estas capturas no demuestra mejor seguimiento. El máximo global del primer ensayo, 530,2 RPM antes del escalón, no fue causado por el módulo de perturbación.

Conclusión: el protocolo +2° está completo y muestra compensación parcial, sin demostrar recuperación robusta del seguimiento de la rampa en las tres repeticiones. El ensayo 2 recupera mayormente el nivel de error previo; debe distinguirse de recuperar la referencia. Los registros no identifican una avería ni justifican por sí solos cambios de firmware. Se conservan ambos lotes para documentar el extra de perturbación reproducible con sus limitaciones; no se cambiaron ganancias ni código.

---

# Revisión conservada del primer ensayo (1/3)

Fuente: captura `mejoras/pert2/PID_pert2_m35_20261202_101541_827347_66ba084b`.
CSV y JSON contrastados con `metricas_control.py`, sigma relativo medido y el plan del lote.

- Captura completa: 197 muestras producidas, enviadas y recibidas; CSV idéntico a las filas numéricas del serial. Sin NaN, líneas inválidas ni vencimientos perdidos. Periodo efectivo 19,996–20,293 ms; 40 pulsos rechazados (no son filas perdidas).
- Perfil y mejora coinciden con el plan. Offset +2° registrado desde 1,301836 s hasta 2,901840 s, 81 muestras; máximo ordenado 139,215°. No se cambió código.
- RPM inicial de la rampa: 1804,0; IAE 324,5 RPM·s; RMSE 151,2 RPM; sesgo −109,3 RPM; saturación 1,53 %; primer cero a 2,921836 s, referencia todavía 232,0 RPM.
- Hay una caída de velocidad antes de la perturbación: a 0,521836 s, 1141,7 RPM frente a 1672,0 RPM de referencia, error −530,2 RPM. El PID libera durante dos muestras (0,522 y 0,542 s, u = 0 y offset = 0). Este máximo global no lo causó el módulo de perturbación, que aún estaba desactivado. El registro no identifica por sí solo una causa física o de medición; no se diagnostica un fallo de firmware.
- Error medio en los 0,5 s previos: −42,8 RPM. Tras el escalón, dentro del tramo evaluado, error medio −131,7 RPM y máximo absoluto 317,7 RPM. La orden normalizada media pasa de 0,1445 en esa ventana previa a 0,1365 en el tramo posterior; ventanas y velocidades distintas, sin atribución causal aislada. No hay liberación completa después del escalón dentro del tramo evaluado.
- Primer retorno a banda durante cinco muestras: 0,28 s después del inicio de perturbación. Posteriormente hay 42 muestras fuera de banda entre las 67 restantes desde ese retorno; no fue recuperación sostenida.
- Cierre `disco_detenido`, STOP confirmado y STATUS final con motor 0 y servo a 90°.

La captura es válida para conservar y continuar las dos repeticiones del mismo protocolo. La compensación observada es parcial; no se afirma rechazo satisfactorio. La irregularidad previa limita la atribución de las métricas globales exclusivamente a +2°. Todavía no hay promedio de tres repeticiones ni conclusión de superioridad frente a +3°.
