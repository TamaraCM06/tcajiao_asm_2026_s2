# Guía del banco: probar todo y confirmar que funciona

Uso interno. Verificar la rama de trabajo del grupo antes de empezar. Desde `proyecto_2_grupal`, con la placa conectada
(agrega `-p <puerto>` si hay más de una). Cada ensayo pide **Enter**: antes, disco detenido y pastilla
sin rozar.

Sesiones nuevas: usar el mismo `--lote entrega_20261202` durante sintonía, comparación y mejoras.
Los históricos no cuentan en este lote. No repetir los humos ya realizados salvo que haga falta
verificar un cambio. Organización y reglas de conservación: [ejecución §3.8](../03_ejecucion.md#38-organización-por-lote-y-conservación-de-evidencia).

**Cómo usarla:** haz cada paso, toma las capturas que pide (pantalla de la terminal y la gráfica que
se abre) y pégalas en un chat con Claude junto con el texto de "Pregúntale a Claude". Si Claude dice
que algo no cuadra, **detente** y avisa antes de seguir. No borres ni edites nada de `datos/`.

## Prompt para Claude (pegar al abrir la sesión)

Abrir Claude Code en `proyecto_2_grupal/` y pegar esto antes del paso 0:

```text
Soy del grupo del Proyecto 2 de CE 1110 (banco de frenado con PID en ESP32). Estoy en la rama
nf/refactor/entrega-final y voy a correr en el banco la guía docs/interno/guia_banco.md.

Antes de empezar, lee completos docs/referencias/enunciado.md (los requisitos que se evalúan),
docs/01-05, articulo/ (secciones y README) y esta guía, y revisa el repo contra ellos:
- Haz una tabla "requisito del enunciado (§1-§6) → dónde está en el código → dónde está en la
  documentación o el artículo → estado (listo / falta medir / falta código / falta texto)".
- Verifica que la documentación describa lo que hace el código (comandos, columnas del CSV,
  parámetros) y dime cualquier diferencia o requisito sin cubrir antes de que toque la placa.
- Corre `python banco.py pruebas` y `python banco.py control --listar`, `--estudio --listar` y
  `--final --listar` para ver qué datos ya existen.

Tu trabajo durante y después de los ensayos:
1. En cada paso te pego capturas (terminal y gráfica). Compáralas con lo que dice la guía y con
   "Qué esperar". Dime claramente si cuadra o no. Si no cuadra, para y ayúdame a encontrar la causa
   con evidencia (el .serial.txt y el JSON del ensayo están en datos/<campaña>/control/) antes de
   proponer cambios al código.
2. Si hay que corregir código: primero una prueba que falle (firmware/tests/), luego el cambio,
   `python banco.py pruebas` en verde y `python banco.py compilar`; me dices cuándo reflashear.
3. En el paso 3 elige las ganancias finales con el criterio de docs/05_control.md §5.5 usando
   articulo/generado/resultados.md y escribe datos/identificacion_acrilico_20_40/control/sintonia.json.
4. Al terminar deja el repo listo para el grupo:
   - articulo/compilar.sh y confirma que sigue en 4 páginas;
   - reemplaza los \pendiente{...} del artículo con análisis basado SOLO en resultados.md y los JSON
     (sintonía y ganancias finales, comparación final, una o dos frases en el abstract, conclusiones
     y recomendaciones); el recuadro \contexto{...} lo dejamos nosotros;
   - si algo en el banco se comportó distinto a docs/05_control.md, anótalo ahí como observación;
   - repite la tabla requisito → código → documentación → estado y dime qué falta para cumplir
     todo el enunciado (incluidos los puntos extra del §4);
   - commits con el formato del historial (datos(control): ..., docs(articulo): ...).
Reglas: no edites ni borres nada de datos/ (tampoco capturas fallidas), no inventes resultados,
```

---

## 0. Preparar (una vez)

```
git branch --show-current
python banco.py preparar
python banco.py pruebas
python banco.py flashear
```

📸 Captura: final de `pruebas` y final de `flashear`.
💬 *"¿Las pruebas pasaron (debe decir ~97 passed) y el flasheo terminó sin error?"*

## 1. Humo: el firmware nuevo funciona (1 ensayo)

```
python banco.py control --lote entrega_20261202 --etiqueta humo
```

📸 Captura: las últimas líneas de la terminal y la gráfica.
💬 *"¿Terminó sin 'Ensayo interrumpido', imprimió la línea IAE/RMSE y la velocidad sigue la rampa
naranja? Abre el JSON más reciente `datos/identificacion_acrilico_20_40/control/lotes/entrega_20261202/individuales/humo/PID_humo_*.json` y dime
si dice `"completo": true` y si `configuracion` tiene el grupo `mejoras`."*

⛔ Si este paso falla, no sigas: manda el `.serial.txt` de ese ensayo.

## 2. Estudio de Ki y Kd (15 ensayos nuevos, tres por variante)

```
python banco.py control --lote entrega_20261202 --estudio --repeticiones 3 --listar
python banco.py control --lote entrega_20261202 --estudio --repeticiones 3
python banco.py control --lote entrega_20261202 --estudio --repeticiones 3 --listar
```

📸 Captura: el último `--listar`.
💬 *"¿Todas las variantes (BASE, I0, I4, D1, D3) dicen 3/3?"*

## 3. Elegir ganancias finales

```
LOTE=entrega_20261202 articulo/compilar.sh
```

📸 Captura: la tabla "Sintonía" de `articulo/generado/resultados.md`.
💬 *"Con el criterio de docs/05_control.md §5.5 (menor IAE, saturación < 20 %, cruces ≤ 2), ¿qué
variante elijo? Escríbeme el `sintonia.json`."* → guárdalo en
`datos/identificacion_acrilico_20_40/control/lotes/entrega_20261202/sintonia.json`.

## 4. Lazo abierto vs. PID (requisito §2.6)

```
python banco.py control --lote entrega_20261202 --final --listar
python banco.py control --lote entrega_20261202 --final
```

📸 Captura: una gráfica de lazo abierto (`LA_...png`) y la tabla "Comparación final" de
`resultados.md` (corre `LOTE=entrega_20261202 articulo/compilar.sh` antes).
💬 *"¿Todas las condiciones tienen 3/3 y el PID sigue mejor la rampa que el lazo abierto?"*

## 5. Puntos extra

Para regiones, perturbación y antibloqueo, pasar las ganancias finales explícitamente con
`--kp … --ki … --kd …`. La campaña de muestreo las carga de la sintonía indicada y las congela en su plan.

| Extra | Comando (×3, excepto la campaña de periodos) |
|---|---|
| Periodos (6 nuevos, una sola ejecución del comando) | `python banco.py control --muestreo --lote muestreo_20261202 --ganancias-de entrega_20261202` |
| Regiones (tres ejecuciones, revisar la primera) | `python banco.py control --lote regiones_20261202 --etiqueta reg --regiones --kp 0.00347449 --ki 0.000209939 --kd 0` |
| Perturbación +2°, nueva repetición (tres ejecuciones, revisar la primera) | `python banco.py control --lote perturbacion2_repeticion_20261202 --etiqueta pert2 --perturbacion 2 --perturbacion-inicio 1000 --kp 0.00347449 --ki 0.000209939 --kd 0` |
| Antibloqueo (completado: tres activados y tres desactivados) | `python banco.py control --lote antibloqueo_rampa600_20261202 --motor 35 --rampa 600 --periodo 20 --max-freno 155 --kp 0.00347449 --ki 0.000209939 --kd 0 --etiqueta ab --antibloqueo`; desactivado: mismo comando sin `--antibloqueo` y con `--etiqueta ab_no`. Orden: ab, ab_no, ab_no, ab, ab, ab_no. El lote rápido anterior queda pausado. |
| Predicción (×1) | `python banco.py predecir --archivo datos/identificacion_acrilico_20_40/control/lotes/entrega_20261202/comparacion/LA_m35/<un LA_...>.csv` |

Para periodos, consultar primero el mismo comando con `--listar`: TS20 y TS40 deben mostrar
0/3 antes de iniciar. Se hacen tres por periodo en pasadas alternadas, guardados por separado;
no se reutilizan BASE ni los A/F históricos. Mantener el montaje durante la campaña y no tocar
el disco en movimiento. Después, `MUESTREO=muestreo_20261202 articulo/compilar.sh` genera las
filas correctas sin sustituir el lote de la comparación final. Ver [control §5.7](../05_control.md).

📸 Captura: la gráfica y las últimas líneas de un ensayo de cada mejora, y la tabla "Mejoras" de
`resultados.md` (después de `LOTE=entrega_20261202 articulo/compilar.sh`).
💬 *"Revisa cada mejora: ¿regiones cambia de región y baja el error?, ¿la perturbación muestra error
máximo y recuperación?, ¿el antibloqueo se activó en `ab` y no en `ab_no`?, ¿la predicción da un RMSE
parecido al 9 % del modelo? Compáralo con lo que predice docs/interno/guia_banco.md, sección
'Qué esperar'."*

## 6. Guardar

```
LOTE=entrega_20261202 articulo/compilar.sh
git add datos articulo
git commit -m "datos(control): estudio, comparacion final y mejoras"
```

📸 Captura: la salida de `compilar.sh`.
💬 *"¿Dice 4 páginas? ¿Qué recuadros PENDIENTE quedan por redactar?"* — y avisa al grupo para el push.

---

## Qué esperar (lo que predice la simulación)

- Ensayo normal: velocidad cerca de la rampa, sin saturar.
- Regiones: error claramente menor que sin regiones (simulado: RMSE ~8 vs. ~19 RPM).
- Perturbación +2°: el error sube ~130 RPM y el PID lo corrige solo en parte antes de detenerse; es
  esperado (el integral es lento).
- Antibloqueo: en simulación nunca se activa; si en el banco se activa, fue una caída real fuera del
  modelo (eso es lo que se quiere mostrar).
- Si algo se aleja mucho de esto, no es necesariamente un error: muéstraselo a Claude con capturas.
