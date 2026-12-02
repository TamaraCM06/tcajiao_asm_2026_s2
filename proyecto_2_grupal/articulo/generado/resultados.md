# Resultados de control (generado por articulo/generar.py)

Campaña `identificacion_acrilico_20_40`. Media ± desviación entre capturas completas; métricas de docs/05_control.md §5.6.

Ámbito: lote `entrega_20261202`.

## Sintonía (§6.5)

| Variante | Kp | Ki | Kd | n | IAE (RPM·s) | RMSE (RPM) | Sesgo (RPM) | Cruces | Saturación (%) |
|---|---|---|---|---|---|---|---|---|---|
| Diseño | 0.00231633 | 0.000209939 | 0 | 0 | — | — | — | — | — |
| BASE | 0.00347449 | 0.000209939 | 0 | 3 | 253 ± 52 | 110.7 ± 20.6 | -4 ± 29 | 1.0 ± 0.0 | 0.4 ± 0.7 |
| I0 | 0.00347449 | 0 | 0 | 3 | 294 ± 34 | 132.9 ± 38.4 | 38 ± 72 | 1.3 ± 0.6 | 0.6 ± 0.6 |
| I4 | 0.00347449 | 0.000839756 | 0 | 3 | 297 ± 32 | 119.6 ± 11.7 | 10 ± 29 | 1.0 ± 0.0 | 1.2 ± 1.0 |
| D1 | 0.00347449 | 0.000209939 | 0.0001 | 3 | 227 ± 75 | 95.0 ± 16.8 | 28 ± 25 | 1.3 ± 1.5 | 0.4 ± 0.7 |
| D3 | 0.00347449 | 0.000209939 | 0.0003 | 3 | 301 ± 48 | 110.5 ± 7.5 | 39 ± 19 | 2.0 ± 1.0 | 0.6 ± 0.6 |

## Casos A-F (§6.5)

| Caso | Motor | Rampa | Ts | n | IAE | RMSE | Sesgo | Frenado (s) | Saturación (%) |
|---|---|---|---|---|---|---|---|---|---|
| A | 35 % | 600 | 20 ms | 0 | — | — | — | — | — |
| B | 35 % | 450 | 20 ms | 0 | — | — | — | — | — |
| C | 35 % | 900 | 20 ms | 0 | — | — | — | — | — |
| D | 30 % | 600 | 20 ms | 0 | — | — | — | — | — |
| E | 25 % | 600 | 20 ms | 0 | — | — | — | — | — |
| F | 35 % | 600 | 40 ms | 0 | — | — | — | — | — |

## Comparación final (§6.5)

Ganancias: finales de control/sintonia.json.

| Condición | n | IAE | RMSE | Sesgo | Frenado (s) | Cruces | Saturación (%) |
|---|---|---|---|---|---|---|---|
| PID 35 % | 3 | 253 ± 52 | 110.7 ± 20.6 | -4 ± 29 | 3.21 ± 0.03 | 1.0 ± 0.0 | 0.4 ± 0.7 |
| Lazo abierto 35 % | 3 | 258 ± 37 | 105.2 ± 17.4 | -8 ± 18 | 3.47 ± 0.18 | 1.0 ± 0.0 | — |
| PID 25 % | 3 | 92 ± 31 | 60.9 ± 9.7 | 25 ± 7 | 1.88 ± 0.31 | 0.7 ± 0.6 | 0.0 ± 0.0 |
| Lazo abierto 25 % | 3 | 150 ± 54 | 99.6 ± 38.1 | 74 ± 47 | 2.12 ± 0.12 | 0.3 ± 0.6 | — |

### Condiciones iniciales de la comparación

| Condición | n | RPM al iniciar el frenado (media ± desviación) |
|---|---|---|
| PID 35 % | 3 | 1936 ± 50 |
| Lazo abierto 35 % | 3 | 1944 ± 115 |
| PID 25 % | 3 | 1149 ± 145 |
| Lazo abierto 25 % | 3 | 1075 ± 83 |

El mismo PWM no garantiza RPM iniciales equivalentes. La saturación de lazo abierto no se registra.

## Comparación de periodos

Lote: `muestreo_20261202`. Motor 35 %, rampa 600 RPM/s, máximo 155°.

TS20: Kp=0.00347449, Ki=0.000209939, Kd=0, Tf=210.037 ms.
TS40: Kp=0.00347449, Ki=0.000209939, Kd=0, Tf=210.037 ms.

| Ts (ms) | n | RPM iniciales | IAE | RMSE | Frenado (s) | Cruces | Saturación (%) | Δt observado mín–máx (ms) |
|---|---|---|---|---|---|---|---|---|
| 20 | 3 | 1973 ± 118 | 248 ± 64 | 103.5 ± 18.0 | 3.23 ± 0.28 | 1.0 ± 0.0 | 0.8 ± 0.7 | 19.986–20.384 |
| 40 | 3 | 1961 ± 87 | 225 ± 24 | 92.1 ± 8.5 | 3.20 ± 0.17 | 0.7 ± 0.6 | 0.0 ± 0.0 | 39.994–40.372 |

Medias ± desviación; comprobar las RPM iniciales antes de atribuir diferencias al periodo.

## Comparación por regiones

Lote: `regiones_20261202`; referencias fijas del plan.

| Configuración | n | RPM iniciales | IAE | RMSE | Frenado (s) | Cruces | Saturación (%) |
|---|---|---|---|---|---|---|---|
| Ganancias fijas | 3 | 1973 ± 118 | 248 ± 64 | 103.5 ± 18.0 | 3.23 ± 0.28 | 1.0 ± 0.0 | 0.8 ± 0.7 |
| Por regiones | 3 | 2023 ± 173 | 268 ± 56 | 102.2 ± 8.7 | 3.38 ± 0.36 | 1.7 ± 1.2 | 7.1 ± 1.9 |

| Captura | Conmutaciones dentro del tramo | Muestras saturadas | Saturadas en alta |
|---|---|---|---|
| lotes/regiones_20261202/mejoras/reg/PID_reg_m35_20261202_072746_247435_663ad02f.json | 5 | 8 | 8 |
| lotes/regiones_20261202/mejoras/reg/PID_reg_m35_20261202_073244_406433_f51eb2f8.json | 3 | 16 | 15 |
| lotes/regiones_20261202/mejoras/reg/PID_reg_m35_20261202_073328_615079_96a394d7.json | 1 | 12 | 12 |

Referencias reutilizadas, sin alternar modos en el tiempo; comparación descriptiva.

## Mejoras (§6.7)

| Condición | n | IAE | RMSE | Sesgo | Extra |
|---|---|---|---|---|---|
| Ts 20 ms | 3 | 248 ± 64 | 103.5 ± 18.0 | -5 ± 11 | |
| Ts 40 ms | 3 | 225 ± 24 | 92.1 ± 8.5 | 5 ± 17 | |
| regiones | 3 | 268 ± 56 | 102.2 ± 8.7 | 13 ± 3 | ver comparación por regiones |
| perturbacion | 0 | — | — | — | |
| antibloqueo | 0 | — | — | — | |

## Predicción sobre datos nuevos

| JSON | RMSE (RPM) | RMSE relativo (%) | Parada medida (s) | Parada modelo (s) |
|---|---|---|---|---|
| lotes/entrega_20261202/comparacion/LA_m35/LA_m35_f137.4_20261202_050316_173747_3b0bba8f_prediccion.json | 123.7 | 6.8 | 3.30 | 3.08 |
