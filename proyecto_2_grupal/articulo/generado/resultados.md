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
| Lazo abierto 35 % | 0 | — | — | — | — | — | — |
| PID 25 % | 0 | — | — | — | — | — | — |
| Lazo abierto 25 % | 0 | — | — | — | — | — | — |

## Mejoras (§6.7)

| Condición | n | IAE | RMSE | Sesgo | Extra |
|---|---|---|---|---|---|
| Ts 20 ms (caso A) | 0 | — | — | — | |
| Ts 40 ms (caso F) | 0 | — | — | — | |
| regiones | 0 | — | — | — | |
| perturbacion | 0 | — | — | — | |
| antibloqueo | 0 | — | — | — | |
