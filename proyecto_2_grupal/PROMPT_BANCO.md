# Prompt: pruebas en el banco y cierre de la evidencia

Uso interno del grupo (no es documentación del proyecto). Rama `nf/refactor/entrega-final`. Sirve
para quien corre el banco, solo o con Claude Code: copiar desde "Contexto" en una sesión abierta en
`proyecto_2_grupal/`, con la placa conectada.

---

## Contexto

Proyecto Grupal 2 de CE 1110 (`ENUNCIADO.md`): banco de frenado con PID digital que mueve el freno
(servo MG90S con zapata) para seguir una rampa decreciente. Entrega: 2 dic 2026, 23:50.

La rama `nf/refactor/entrega-final` deja el código completo y probado **en la PC**; falta correrlo en
el banco, guardar la evidencia y completar el texto. La documentación describe el sistema como es:
`docs/05_ensayos_y_modelo.md` (modelo), `docs/06_control_pid.md` (control, campañas, mejoras,
métricas y formato), `docs/04_capturas_y_graficas.md` (comandos y dónde queda cada evidencia) y el
artículo (`articulo/`). Léelos antes de empezar.

### Qué cambió en esta rama (respecto a `development`)

- `herramientas/derivados_modelo.py`: única fuente de ganancias, curva inversa, variantes del
  estudio, ángulo de lazo abierto y parámetros de las mejoras (lo usan `control_pid.py` y el artículo).
- `herramientas/metricas_control.py`: IAE, RMSE, sesgo, cruces, saturación, tiempo de frenado,
  recuperación y antibloqueo; reproduce exactamente las cifras ya publicadas en el artículo.
- Firmware: comandos `PIDG` (regiones), `PIDX` (perturbación) y `PIDA` (antibloqueo), grupo
  `mejoras` en `CONFIG` y CSV PID de 10 columnas. Las capturas viejas de 7 columnas se siguen leyendo.
- `control_pid.py`: `--etiqueta`, `--lazo-abierto`, `--final`, `--regiones`, `--perturbacion`,
  `--antibloqueo`, motor ≤ 40 %, métricas al terminar, simulador con las mismas mejoras. Las
  capturas existentes siguen contando en `--listar` (hay pruebas que lo verifican).
- `banco.py predecir --archivo <csv>`: predicción de un lazo abierto nuevo con el modelo.
- `articulo/generar.py`: tablas de sintonía, casos, comparación final y mejoras desde `datos/`, más
  `articulo/generado/resultados.md`.
- 97 pruebas en verde (`python banco.py pruebas`) y firmware compilado con ESP-IDF 5.5.

### Lo que ya predice la simulación (para comparar con el banco, no para reportar como medido)

- Regiones: con `--regiones` el error de seguimiento baja mucho (simulado: RMSE ~8 frente a ~19 RPM).
- Perturbación de +2°: el PI corrige solo en parte dentro de un frenado de ~2 s (el integral es lento);
  el error crece ~130 RPM. Con +5° el freno mínimo ya frena más que la rampa, por eso el valor es 2°.
- Antibloqueo: en simulación no se activa nunca, porque la planta simulada no decelera más de lo
  que explica el modelo. Si en el banco se activa, es una caída real que el modelo no explica.

## Reglas

- **No edites ni borres nada de `datos/`**, tampoco capturas fallidas: el JSON dice por qué no cuentan.
- Si un ensayo falla, guarda la salida, revisa el `.serial.txt` de ese intento y busca la causa antes
  de cambiar código. Si cambias código: prueba primero (`firmware/tests/`), `python banco.py pruebas`
  en verde, `python banco.py compilar` y volver a flashear.
- Las capturas de pantalla son opcionales; si las tomas, van a `docs/capturas/AAAAMMDD_descripcion.png`.
- Commits con el formato del historial (`datos(control): ...`, `docs(articulo): ...`). **Sin
  `Co-Authored-By` ni atribución a Claude.** No hagas push, merge ni tag sin preguntar.
- No escribas resultados que no salgan de `articulo/generado/resultados.md` o de los JSON.

## Pasos en el banco, en orden

Desde `proyecto_2_grupal`, con `-p <puerto>` si hay más de una placa. Cada ensayo pide Enter.

0. **Preparar.** `python banco.py preparar` (una vez), `python banco.py pruebas`,
   `python banco.py flashear`. Banco revisado: disco fijo, goma sin rozar en 90°, fuentes conectadas.
1. **Humo (1 ensayo).** `python banco.py control --etiqueta humo`. Debe terminar con una línea
   `IAE … RMSE …`, un CSV cuya cabecera tiene 10 columnas y un JSON con `"completo": true` y el grupo
   `mejoras` en `configuracion`. Si falla, detente aquí: el resto depende de esto.
2. **Estudio de Ki/Kd (8 ensayos).** `python banco.py control --estudio --listar` y luego
   `python banco.py control --estudio`. Al terminar, `--estudio --listar` debe dar 2/2 en todas las
   variantes.
3. **Ganancias finales.** `articulo/compilar.sh` y abrir `articulo/generado/resultados.md` (sección
   Sintonía). Elegir con el criterio de `docs/06` §6.5 (menor IAE, saturación < 20 %, cruces ≤ 2; no
   combinar Ki y Kd sin validar) y crear `datos/identificacion_acrilico_20_40/control/sintonia.json`
   con el formato de `docs/06` §6.5 y una frase de criterio.
4. **Comparación final.** `python banco.py control --final --listar` (dice cuántas faltan; si las
   ganancias finales son las de diseño ya hay 2 de 3 PID por velocidad) y `python banco.py control --final`.
5. **Mejoras.** Usa las ganancias finales con `--kp --ki --kd` (o las de diseño si no cambiaron):
   - Regiones (3): `python banco.py control --etiqueta reg --regiones --kp … --ki … --kd …`.
   - Perturbación (3): `python banco.py control --etiqueta pert --perturbacion 2 --kp … --ki … --kd …`.
   - Antibloqueo (3 + 3): `python banco.py control --etiqueta ab --motor 25 --rampa 2500 --max-freno 159
     --antibloqueo` y lo mismo sin `--antibloqueo` con `--etiqueta ab_no`.
   - Periodos: A (20 ms) y F (40 ms) ya tienen 2 capturas cada uno; para la tercera repetición,
     `python banco.py control --etiqueta ts20` y `python banco.py control --etiqueta ts40 --periodo 40`.
   - Predicción: `python banco.py predecir --archivo datos/identificacion_acrilico_20_40/control/LA_<una
     captura de la comparación final>.csv --sin-abrir-grafica`.
6. **Commit de los datos**: `git add datos/` y `datos(control): estudio, comparacion final y mejoras`.

## Cierre del texto

1. `articulo/compilar.sh`: las tablas reemplazan solas los recuadros reservados. Debe seguir en
   4 páginas; si no, recortar texto, no tablas.
2. Reemplazar los `\pendiente{...}` restantes con análisis basado en `resultados.md`: sintonía y
   ganancias finales (Sección VI), comparación final (Sección VII), una o dos frases de resultados en
   el abstract (150-250 palabras) y conclusiones y recomendaciones.
3. El recuadro `\contexto{...}` de la Sección III lo completa el grupo (foto, materiales, cambios desde
   la Tarea 2, protecciones). La foto va en `articulo/figuras/`.
4. Revisar que `docs/06` siga describiendo lo que pasó en el banco; si algo se comportó distinto,
   documentar la observación (no cambiar la especificación para que calce sin entender por qué).
5. Commit `docs(articulo): resultados del banco` y avisar para el PR a `development`.
