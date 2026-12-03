# Cobertura de la entrega

Consulta de respaldo del [guion de defensa](defensa.md).

## Revisión de cobertura de entrega (3 de diciembre de 2026)

Lote `entrega_20261202`: 15 capturas de sintonía y 12 capturas de comparación
(tres PID de 35 % reutilizados de BASE; nueve capturas finales nuevas). No se descartan intentos
ni se modifican los originales. «Listo» indica evidencia en el repositorio, no reemplaza la defensa.

| Requisito del enunciado | Código o evidencia | Documentación/artículo | Estado |
|---|---|---|---|
| §1: disco, motor, freno, sensor, microcontrolador y registro | `firmware/src/{motor,servo_freno,sensor_optico,aplicacion}.c`; CSV reales | `docs/01_conexiones.md`, secciones 03 y 05 | listo |
| §1: freno unilateral y referencias alcanzables | `controlar_pid`, `pid_rampa_no_alcanzable`, saturación y anti-windup | `docs/05_control.md` §5.1; sección 05 | listo |
| §2.1: literatura, rotación, fricción, identificación y PID | No aplica código | Sección 02, citas y `referencias.bib` | listo |
| §2.2: materiales, esquema y planta reproducible | `sdkconfig.defaults`, esquema SVG, capturas y contexto del grupo | `docs/01_conexiones.md`, sección 03 | descripción y fotos incorporadas; dimensiones nominales, fijación con silicón y límites de protección explícitos |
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
| §3: demostración en vivo y explicación del sistema | Capturas y pruebas acreditan ejecución; fijación confirmada por el grupo | Guion y `docs/01_conexiones.md` | demostrar funcionamiento y protección de partes móviles; guarda no documentada; no se reportan protecciones eléctricas adicionales |
| §4.1: antibloqueo simplificado | `antibloqueo_libera`, PIDA; lote `antibloqueo_rampa600_20261202`, 3/3 por modo, una activación por habilitado | `docs/05_control.md` §5.7, informe del lote y artículo sección VII | listo en código, datos y análisis: liberación/reanudación verificadas, sin ventaja de seguimiento ni bloqueo físico demostrado; falta defensa |
| §4.2: comparación de periodos | Lote `muestreo_20261202`: 3/3 a 20 ms y 3/3 a 40 ms, ganancias finales iguales | `resultados.md` y `docs/05_control.md` §5.7 | listo en implementación, datos y análisis; falta demostrarlo en defensa |
| §4.3: regiones | `actualizar_region`, PIDG; lote `regiones_20261202`, 3/3 frente a referencias TS20 | §5.7 y `resultados.md`: conmutación verificada, sin ventaja uniforme | listo en implementación, datos y análisis; falta demostración en defensa |
| §4.4: perturbación reproducible | PIDX; lotes `perturbacion3_20261202` y `perturbacion2_repeticion_20261202`, 3/3 cada uno, referencias TS20 verificadas | §5.7, informes de los lotes, `resultados.md` y sección VII del artículo | listo en datos, análisis y artículo: compensación parcial, sin recuperación robusta de la rampa; distinguir banda del error previo; falta defensa |
| §4.5: identificación semiautomática y predicción nueva | Adquisición/ajuste; predicción de LA terminado en `3b0bba8f` | `resultados.md`, §5.5: RMSE 6,8 %, tiempos 3,30/3,08 s | listo en código/datos/análisis; demostrar el flujo en defensa |
| §5: trabajo incremental, equipo y ramas | Historial con varios autores; `master` y `development` | Repositorio | listo en evidencia local; verificar acceso del profesor |
| §5: nombre, integración y etiqueta de entrega | Nombre actual termina `_s2`, enunciado dice `_s1`; flujo de entrega mediante development y master | Enunciado §5 e historial de Git | confirmar convención/acceso del profesor; etiqueta final a cargo del usuario |
| §6: artículo IEEE, abstract inglés y seis keywords | LaTeX y generador desde datos | Abstract con 183 palabras aproximadas; artículo completo | listo: PDF recompilado de 4 páginas, incluidas referencias |
| §6: resultados, conclusiones y recomendaciones | Tablas y macros derivadas de CSV/JSON | Secciones 03–08; materiales y alcance incorporados | documentación completada con las limitaciones experimentales declaradas |
| §6: defensa y entrega de fuentes | Código, evidencia y artículo versionados | Este guion | demostración en defensa y etiqueta de entrega a cargo del grupo |

Las mejoras del §4 son opcionales y no sustituyen lo básico. No se declara una mejora uniforme:
al 25 % los errores medios del PID son menores; al 35 % el IAE es comparable y el RMSE algo mayor.
La equivalencia inicial y la dispersión impiden una conclusión causal o estadística fuerte.

La descripción del montaje ya no contiene un recuadro para completar. El cierre documental no
acredita protecciones físicas que no se han documentado ni convierte dimensiones nominales en
medidas verificadas. El grupo confirma la fijación con silicón y un contrapeso de MDF en la cara
opuesta. La equivalencia inicial, la protección de partes móviles, la demostración y el
etiquetado de la entrega siguen siendo asuntos distintos de la redacción del artículo.
