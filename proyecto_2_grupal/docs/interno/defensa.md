# Defensa en vivo (15 min)

Uso interno. Orden de la demostración contra el §3 del [enunciado](../referencias/enunciado.md)
(requisitos mínimos) y el §4 (puntos extra, solo si lo mínimo funcionó). Todo desde
`proyecto_2_grupal`; cada ensayo deja CSV, JSON y PNG en `datos/`, así que si algo falla en vivo se
muestra la captura guardada.

## Antes de entrar

- `python banco.py pruebas` en verde y `python banco.py flashear` con el firmware de la rama entregada.
- Disco fijo y cubierto, goma sin rozar en 90° (girar a mano), fuentes de 5 V (servo) y 12 V (motor).
- `articulo/compilar.sh` y abiertos: `articulo/articulo.pdf` y `articulo/generado/resultados.md`.
- Nada más usando el puerto serie.

## Requisitos mínimos (§3), en orden

| # | Requisito del enunciado | Comando | Qué se ve |
|---|---|---|---|
| 1 | Giro estable del disco y medición de velocidad | `python banco.py consola --nombre Defensa` y en la consola `motor 35`, `estado`, `parar` | RPM en vivo; meseta de ~1900 RPM |
| 2 | Frenado controlable por el actuador | En la consola: `ensayo 35 140` y luego `ensayo 35 152` | Dos frenados con pendientes distintas (resumen y PNG) |
| 3 | Adquisición y registro de señales | (lo dejan los dos ensayos anteriores) | `datos/Defensa_m35_f140_01.csv/.json/.png` |
| 4 | Ejecución real del PID digital | `python banco.py control --motor 35 --rampa 600` | La placa ejecuta el PID cada 20 ms; métricas al final |
| 5 | Seguimiento de una referencia decreciente | (el mismo ensayo) | PNG: velocidad sobre la rampa, error y ángulo |
| 6 | Comparación lazo abierto vs. cerrado | `python banco.py control --motor 35 --lazo-abierto` | Freno fijo (137,4°) contra la misma rampa; tabla "Comparación final" de `resultados.md` y del artículo |
| 7 | Explicar modelo, muestreo y parámetros PID | Artículo, Secciones IV y V | Ver respuestas abajo |
| — | Seguridad | — | Disco fijo, partes cubiertas, motor ≤ 40 %, freno ≤ 159°, `STOP`/Ctrl+C |

## Puntos extra (§4)

Mostrar el ensayo en vivo y la tabla de tres repeticiones ya medidas (`resultados.md`, "Mejoras").

| Extra | Pts | Comando en vivo | Qué se ve |
|---|---|---|---|
| Identificación semiautomática | 2 | `python banco.py control --listar` (muestra la campaña); `python banco.py predecir --archivo <LA_ de la comparación final>` | `banco.py pid` corre la campaña sola y `banco.py modelo` ajusta y valida; el modelo predice un ensayo nuevo con su RMSE |
| Periodos de muestreo | 3 | `python banco.py control --periodo 40` | Mismo seguimiento con la mitad de muestras; tabla A (20 ms) vs. F (40 ms) |
| Regiones de operación | 3 | `python banco.py control --regiones` | Columna `region` cambia al cruzar 1380 RPM; menor error que con ganancias fijas |
| Rechazo de perturbaciones | 2 | `python banco.py control --perturbacion 2` | A 1 s se suma roce (+2°) que el PID no conoce; error máximo y recuperación |
| Antibloqueo simplificado | 5 | `python banco.py control --motor 25 --rampa 2500 --max-freno 159 --antibloqueo` | Columna `antibloqueo` en 1 cuando la caída supera el umbral; comparar con el mismo comando sin `--antibloqueo` |

Si se usan ganancias finales distintas de las de diseño, agregar `--kp … --ki … --kd …` a los
comandos de control (están en `datos/<campaña>/control/sintonia.json`).

## Respuestas para el punto 7

- **Modelo:** fricción de Coulomb más viscosa, mapa estático ángulo → desaceleración con zona muerta
  hasta 133° y respuesta de primer orden (36 ms a alta velocidad, 420 ms a baja). Validado con 4
  ensayos fuera del ajuste: error del 9 % de la velocidad inicial (docs/04 §2).
- **Por qué no una sola función de transferencia:** el mapa no es lineal (una recta se aleja 24 %).
  Con la inversa del mapa, la planta que ve el PI sí es lineal: −Dmax/((s+b)(τs+1)).
- **Muestreo 20 ms:** trama del servo; 14 y 4,4 pulsos por periodo; 21 periodos por τ_bajo; frecuencia
  de muestreo 528 veces el cruce.
- **Ganancias:** Ki = Kp·b pone el cero del PI sobre el polo de fricción; Kp·Dmax = 1/(4τ) da ζ = 1;
  Kd = 0 porque el ruido diferenciado equivale a 2,7·Dmax. Luego la sintonía experimental (Tabla II).
- **Saturación y anti-windup:** u ∈ [0, 1]; el integral no se actualiza si u satura en el sentido del
  error; la rampa se rechaza si no es alcanzable.
- **Por qué frenar antes no es mejor ABS:** el mínimo tiempo es freno al máximo, es decir, bloquear la
  rueda; se evalúa seguimiento y repetibilidad.
