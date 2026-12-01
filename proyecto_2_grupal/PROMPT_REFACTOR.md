# Prompt: refactor final del Proyecto 2

Uso interno del grupo (no es documentación del proyecto). Copiar desde "Contexto" en una sesión
nueva de Claude Code abierta en `proyecto_2_grupal/`, sobre `development` actualizado.

---

## Contexto

Proyecto Grupal 2 de CE 1110 (`ENUNCIADO.md`): banco de frenado con disco, motor CD, servo MG90S con
zapata, sensor LM393 de 20 ranuras y ESP32 (ESP-IDF 5.5); un PID digital mueve el freno para seguir
una rampa decreciente. Entrega: 2 dic 2026, 23:50.

La documentación ya describe el sistema completo y terminado. Tu trabajo es un **refactor final**:
que el código haga exactamente lo que dice la documentación, que todo sea consistente (nombres,
estilo, una sola fuente para cada cálculo) y que el repositorio quede listo para la evaluación.

### Fuentes de verdad, en este orden

1. `ENUNCIADO.md`.
2. `docs/05_ensayos_y_modelo.md` (modelo), `docs/06_control_pid.md` (control, campañas, mejoras,
   protocolo y formato de datos) y el artículo (`articulo/secciones/*.tex`).
3. El código.

Si el código contradice a 2, se corrige el código. Si algo de 2 es imposible o contradice al
enunciado, **detente y repórtalo** con evidencia; no lo cambies en silencio. Los docs `02`, `03` y
`04` describen el flujo y la ejecución: esos sí se actualizan para reflejar el código al final.

### Lee primero, completos

`ENUNCIADO.md`, `docs/05` §2, `docs/06`, `articulo/README.md`, `firmware/src/aplicacion.c`,
`firmware/src/pid_controller.c`, `firmware/src/comandos.c`, `herramientas/control_pid.py`,
`herramientas/pruebas_pid.py`, `herramientas/identificar_csv.m`, `banco.py`, `articulo/generar.py`
y las pruebas (`firmware/tests/`).

## Estado actual (revisado el 1 dic sobre `development`, commit 1f0bb10)

- Identificación: 32 ensayos completos y modelo validado en `datos/identificacion_acrilico_20_40/`.
- Firmware: PID con anticipación, saturación, anti-windup, inversa de la curva, servo en CPU1 y
  cierre por parada continua. Comandos `PID`, `PIDM`, `PIDR`, `PIDF`, `PIDP`, `ENSAYOPID`.
- PC: `control_pid.py` con `--simular`, `--listar`, `--pendientes` (casos A-F) y `--estudio`
  (Ki/Kd); resincronización de `STOP`, `.serial.txt` y `lineas_invalidas`.
- Datos de control: 35 intentos reales, 24 completos. Casos A-F: 2/2 cada uno. Kp: Kp0 y 1,5·Kp0
  medidos. Estudio: `BASE` 2/2; `I0`, `I4`, `D1` y `D3` 0/2. Las 5 fallas `STOP: sin confirmacion`
  son anteriores a la resincronización; después solo hubo un `pid_sensor_invalido`.
- `python banco.py pruebas`: 73 pasan y 2 fallan (`test_graficas_captura.py`) cuando falta PySide6
  en el entorno; no es un fallo del código, pero las pruebas deben saltarse en ese caso.
- `articulo/compilar.sh`: 4 páginas; reserva espacio para la tabla de sintonía, la tabla final y la
  figura final, que se llenan solas cuando `generar.py` crea esos archivos.

## Qué falta: funcionalidad

Cada punto remite a la sección de `docs/06` que lo define. Implementa exactamente eso.

1. **Métricas** (§6.6): `herramientas/metricas_control.py` con el tramo evaluado y todas las
   métricas, incluidas las de perturbación y antibloqueo (§6.7). `control_pid.py` imprime el resumen
   al terminar y lo guarda en el JSON.
2. **Comparación final** (§6.5): `--lazo-abierto [θ]` (sin θ, el ángulo con D(θ) = α − c − b·ω0/2,
   con ω0 = meseta de `niveles.json`), que corre `ENSAYO` y guarda `LA_...` con su JSON. Campaña
   reanudable como `--pendientes` para 3 repeticiones de PID y de lazo abierto a motor 35 % y 25 %,
   rampa 600, con las ganancias finales. Hoy los casos usan 2 repeticiones y el enunciado pide 3.
3. **Seguridad** (§6.3): `--motor` > 40 % rechazado en `control_pid.py` y `banco.py control`.
4. **Mejoras** (§6.7-6.8):
   - Firmware: comandos `PIDG`, `PIDX`, `PIDA` (caben en los 3 valores de `comando_t`; cuidado con la
     comprobación de rango `COMANDO_PID..COMANDO_PIDF` en `aplicacion.c`), su lógica en
     `controlar_pid` y el CSV PID de 10 columnas. `PID` las reinicia. `informar_configuracion` las
     reporta.
   - PC: `--regiones`, `--perturbacion Δθ` (inicio 1000 ms por omisión), `--antibloqueo`,
     `--etiqueta`; lectura de 10 columnas sin dejar de leer las capturas de 7 que ya existen; el
     simulador reproduce los mismos modos.
   - `banco.py predecir <csv>`: misma ecuación que `identificar_csv.m`; con una captura de
     `validacion/` el RMSE debe coincidir con `modelo/validacion.csv`.
   - `banco.py` declara cada opción explícitamente: agrega y reenvía las nuevas.
5. **Artículo** (`articulo/generar.py`), solo si hay datos:
   - `tabla_sintonia.tex`: Kp0 y 1,5·Kp0 más las variantes de `--estudio`, con IAE, RMSE, sesgo,
     cruces y saturación.
   - `tabla_final.tex` y `fig_final.pdf` (una columna, ~1,8 in de alto, dos paneles 35/25 %).
   - `tabla_casos.tex` (A-F) y `tabla_mejoras.tex` para la defensa (no van en el artículo).
   - El PDF debe seguir en 4 páginas.

## Qué falta: refactor y consistencia

1. **Una sola fuente para cada cálculo.** Las ganancias de diseño están en tres lugares:
   `identificar_csv.m` (las guarda en `modelo.json` con Dmax a 159°), `control_pid.preparar` (Dmax a
   `--max-freno`) y `articulo/generar.py`. Lo mismo pasa con σ_rel, el ángulo de lazo abierto y los
   parámetros de las mejoras. Crea `herramientas/derivados_modelo.py` y que `control_pid.py` y
   `generar.py` lo usen. `modelo.json` puede conservar sus campos `pid` como referencia de diseño.
2. **Constantes del estudio.** `campana_estudio` escribe `0.00347449` a mano y `ESTUDIO` repite
   `0.000209939`. Exprésalos como múltiplos de las ganancias base (Kp = 1,5·Kp0; Ki ∈ {0, 1, 4}·Ki0;
   Kd ∈ {0, 1e-4, 3e-4}). **Ojo:** `cobertura()` compara el perfil guardado con
   `rel_tol=1e-9`; si los valores derivados no reproducen los guardados, las capturas existentes dejan
   de contar. Agrega una prueba que lo verifique contra los JSON reales.
3. **Estilo.** El bloque PID de `aplicacion.c` y casi todo `control_pid.py` usan varias sentencias por
   línea, `;` y `if` en una línea, a diferencia del resto del repositorio (`consola.py`, otros módulos
   del firmware). Reformatea al estilo del resto **sin cambiar el comportamiento**: identificadores y
   comentarios en español y la misma densidad de comentarios.
4. **Pruebas dependientes del entorno.** Las dos pruebas del visor deben saltarse con
   `pytest.importorskip("PySide6")` (o equivalente) si falta PySide6.
5. **Código muerto.** `herramientas/visualizar_ensayo.m` solo lo cita el README (es de la Tarea 2,
   que empaqueta desde su commit de entrega). Confírmalo y elimínalo o justifica conservarlo.
   Revisa si queda algo más sin uso.
6. **Documentación del flujo**, al final y según el código:
   - `docs/03_flujo.md`: el punto "Lo que viene" del orden de lectura y el flujo del PID
     (`banco.py control` → `control_pid.py` → comandos PID → `controlar_pid` → CSV). Quita la sección
     "Estado de la modificación".
   - `docs/04_capturas_y_graficas.md`: §1.6 "Tres capturas conservadas" y §1.7 "Estado y
     verificación" están desactualizadas. Ese doc es el lugar de los pasos para correr todo; agrega
     los comandos de control y de campañas o enlaza a `docs/06` §6.4-6.5.
   - `docs/06`: la tabla de comandos y los nombres de archivo deben coincidir con lo implementado.
   - `README.md`: el árbol de `herramientas/` y el índice.

## Reglas

- TDD: cada cambio de comportamiento lleva primero una prueba que falla (escenario en
  `firmware/tests/pruebas_host.c` para el firmware, pytest para Python). Los refactors de estilo
  deben dejar todas las pruebas en verde sin cambiarlas.
- No tienes la placa: todo se verifica en la PC (`banco.py pruebas`, `--simular`, `--listar`).
  Puedes pedir al usuario una captura de pantalla o la salida de un comando en el banco si aporta
  evidencia que no puedes obtener, pero no es obligatorio; si no la hay, sigue y dilo en el reporte.
- **No inventes ni edites datos** de `datos/`. Las capturas, incluidas las fallidas, se conservan.
- Git: rama desde `development` (`<iniciales>/refactor/final`), un commit por tema con el formato del
  historial (`refactor(firmware): ...`, `feat(control): ...`). **Sin `Co-Authored-By` ni atribución a
  Claude** en commits ni PR. No hagas push, merge ni tag sin preguntar.

## Verificación al terminar

- `python banco.py pruebas` en verde y `python banco.py compilar` sin errores.
- `articulo/compilar.sh`: 4 páginas, y `git diff articulo/generado/valores.tex` sin cambios salvo los
  que expliques (el refactor no debe mover ningún número).
- Cada comando de `docs/04` y `docs/06` existe con esa sintaxis (`--help`, `--simular` o `--listar`).
- Tabla final "sección de docs/06 → archivo:línea → prueba", que demuestre que cada punto está
  implementado, más la lista de lo que necesita el banco para cerrarse (ensayos por correr).
