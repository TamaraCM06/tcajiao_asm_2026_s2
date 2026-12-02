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
| Rechazo de perturbaciones | 2 | `python banco.py control --perturbacion 3` | A 1 s se suma roce (+3°) que el PID no conoce; error máximo y recuperación |
| Antibloqueo simplificado | 5 | `python banco.py control --lote antibloqueo_rampa600_20261202 --motor 35 --rampa 600 --max-freno 155 --kp 0.00347449 --ki 0.000209939 --kd 0 --antibloqueo` | Columna `antibloqueo` en 1 cuando la caída supera el umbral; comparar con el mismo comando sin `--antibloqueo` |

Si se usan ganancias finales distintas de las de diseño, agregar `--kp … --ki … --kd …` a los
comandos de control (están en `datos/<campaña>/control/lotes/entrega_20261202/sintonia.json`).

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


## Revisión de cobertura después de la comparación (2 de diciembre de 2026)

Lote `entrega_20261202`: 15 capturas de sintonía y 12 capturas de comparación
(tres PID de 35 % reutilizados de BASE; nueve capturas finales nuevas). No se descartan intentos
ni se modifican los originales. «Listo» indica evidencia en el repositorio, no reemplaza la defensa.

| Requisito del enunciado | Código o evidencia | Documentación/artículo | Estado |
|---|---|---|---|
| §1: disco, motor, freno, sensor, microcontrolador y registro | `firmware/src/{motor,servo_freno,sensor_optico,aplicacion}.c`; CSV reales | `docs/01_conexiones.md`, secciones 03 y 05 | listo |
| §1: freno unilateral y referencias alcanzables | `controlar_pid`, `pid_rampa_no_alcanzable`, saturación y anti-windup | `docs/05_control.md` §5.1; sección 05 | listo |
| §2.1: literatura, rotación, fricción, identificación y PID | No aplica código | Sección 02, citas y `referencias.bib` | listo |
| §2.2: materiales, esquema y planta reproducible | `sdkconfig.defaults`, esquema SVG, capturas | `docs/01_conexiones.md`, sección 03 | foto incorporada; falta texto: materiales/medidas confirmadas, protecciones y evolución del montaje a cargo del grupo |
| §2.2: arranque y frenado variable | Barrido y capturas de identificación | `docs/04_modelo.md`; secciones 03–04 | listo; repetibilidad inicial limitada, declarada |
| §2.3: entradas conocidas, modelo y límites | `campana_identificacion.py`, `modelo_planta.m`, `identificar_csv.m`; 32 completos | `docs/04_modelo.md`, sección 04 | listo |
| §2.3: validación independiente, polos, ceros y muestreo | Cuatro validaciones y `modelo.json` | `docs/04_modelo.md`, sección 04 | listo |
| §2.4: PID discreto, límites, filtro y anti-windup | `pid_controller.c`, `controlar_pid` y pruebas | `docs/05_control.md`, sección 05 | listo |
| §2.4: parámetros y polos del controlador/lazo | Diseño auxiliar y `polos_pi_con_anticipacion`, contrastado con estado discreto | Sección 05 distingue ambos análisis; modelo local sin saturación | listo dentro del alcance declarado |
| §2.5: estudio de Kp, Ki y Kd | Kp en histórico; Ki/Kd con 3 repeticiones por variante en lote nuevo | Sección 06, `resultados.md` | listo |
| §2.5: ganancias elegidas y justificación | `control/lotes/entrega_20261202/sintonia.json`, hashes y fuentes | Sección 06; observaciones de §5.5 | listo: BASE; no se afirma óptimo global |
| §2.6: tres repeticiones, dos velocidades, LA frente a PID | 3/3 en las cuatro condiciones | Tabla final, figura comparativa y sección 07 | listo en cantidad y señales |
| §2.6: condiciones iniciales equivalentes | RPM iniciales en JSON y CSV; dispersión mayor al nivel bajo | Sección 07 y observaciones de §5.5 | falta medir si se exige equivalencia estricta: banda previa y nueva comparación controlada |
| §2.6: IAE/RMSE, tiempo, oscilaciones, saturación y variabilidad | `metricas_control.py`; JSON y tablas | Sección 07; saturación LA no disponible, declarada | listo para los indicadores registrados; limitaciones explícitas |
| §2.6: menor tiempo no demuestra mejor ABS | No aplica código | Sección 07 | listo |
| §3: demostración en vivo y explicación del sistema | Capturas y pruebas acreditan ejecución; falta defensa | Guion de esta página y documentación | falta medir: demostración en vivo y verificación de protecciones |
| §4.1: antibloqueo simplificado | `antibloqueo_libera`, PIDA; lote `antibloqueo_rampa600_20261202`, 3/3 por modo, una activación por habilitado | `docs/05_control.md` §5.7, informe del lote y artículo sección VII | listo en código, datos y análisis: liberación/reanudación verificadas, sin ventaja de seguimiento ni bloqueo físico demostrado; falta defensa |
| §4.2: comparación de periodos | Lote `muestreo_20261202`: 3/3 a 20 ms y 3/3 a 40 ms, ganancias finales iguales | `resultados.md` y `docs/05_control.md` §5.7 | listo en implementación, datos y análisis; falta demostrarlo en defensa |
| §4.3: regiones | `actualizar_region`, PIDG; lote `regiones_20261202`, 3/3 frente a referencias TS20 | §5.7 y `resultados.md`: conmutación verificada, sin ventaja uniforme | listo en implementación, datos y análisis; falta demostración en defensa |
| §4.4: perturbación reproducible | PIDX; lotes `perturbacion3_20261202` y `perturbacion2_repeticion_20261202`, 3/3 cada uno, referencias TS20 verificadas | §5.7, informes de los lotes, `resultados.md` y sección VII del artículo | listo en datos, análisis y artículo: compensación parcial, sin recuperación robusta de la rampa; distinguir banda del error previo; falta defensa |
| §4.5: identificación semiautomática y predicción nueva | Adquisición/ajuste; predicción de LA terminado en `3b0bba8f` | `resultados.md`, §5.5: RMSE 6,8 %, tiempos 3,30/3,08 s | listo en código/datos/análisis; demostrar el flujo en defensa |
| §5: trabajo incremental, equipo y ramas | Historial con varios autores; `master` y `development` | Repositorio | listo en evidencia local; verificar acceso del profesor |
| §5: nombre, integración y etiqueta de entrega | Nombre actual termina `_s2`, enunciado dice `_s1`; entrega aún en rama de trabajo | Enunciado §5 | falta texto: confirmar convención/acceso; pendiente integración y etiqueta final del grupo |
| §6: artículo IEEE, abstract inglés y seis keywords | LaTeX y generador desde datos | Abstract con 183 palabras aproximadas; artículo completo | listo: PDF recompilado de 4 páginas, incluidas referencias |
| §6: resultados, conclusiones y recomendaciones | Tablas y macros derivadas de CSV/JSON | Secciones 06–08, sin pendientes de análisis | listo; contexto azul a cargo del grupo |
| §6: defensa y entrega de fuentes | Código, evidencia y artículo locales | Este guion | falta medir: defensa y cierre de entrega |

Las mejoras del §4 son opcionales y no sustituyen lo básico. No se declara una mejora uniforme:
al 25 % los errores medios del PID son menores; al 35 % el IAE es comparable y el RMSE algo mayor.
La equivalencia inicial y la dispersión impiden una conclusión causal o estadística fuerte.
