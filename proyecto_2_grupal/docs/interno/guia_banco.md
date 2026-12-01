# Guía del banco: probar todo y confirmar que funciona

Uso interno. Rama `nf/refactor/entrega-final`. Desde `proyecto_2_grupal`, con la placa conectada
(agrega `-p <puerto>` si hay más de una). Cada ensayo pide **Enter**: antes, disco detenido y goma
sin rozar.

**Cómo usarla:** haz cada paso, toma las capturas que pide (pantalla de la terminal y la gráfica que
se abre) y pégalas en un chat con Claude junto con el texto de "Pregúntale a Claude". Si Claude dice
que algo no cuadra, **detente** y avisa antes de seguir. No borres ni edites nada de `datos/`.

---

## 0. Preparar (una vez)

```
git switch nf/refactor/entrega-final
python banco.py preparar
python banco.py pruebas
python banco.py flashear
```

📸 Captura: final de `pruebas` y final de `flashear`.
💬 *"¿Las pruebas pasaron (debe decir ~97 passed) y el flasheo terminó sin error?"*

## 1. Humo: el firmware nuevo funciona (1 ensayo)

```
python banco.py control --etiqueta humo
```

📸 Captura: las últimas líneas de la terminal y la gráfica.
💬 *"¿Terminó sin 'Ensayo interrumpido', imprimió la línea IAE/RMSE y la velocidad sigue la rampa
naranja? Abre el JSON más reciente `datos/identificacion_acrilico_20_40/control/PID_humo_*.json` y dime
si dice `"completo": true` y si `configuracion` tiene el grupo `mejoras`."*

⛔ Si este paso falla, no sigas: manda el `.serial.txt` de ese ensayo.

## 2. Estudio de Ki y Kd (8 ensayos)

```
python banco.py control --estudio --listar
python banco.py control --estudio
python banco.py control --estudio --listar
```

📸 Captura: el último `--listar`.
💬 *"¿Todas las variantes (BASE, I0, I4, D1, D3) dicen 2/2?"*

## 3. Elegir ganancias finales

```
articulo/compilar.sh
```

📸 Captura: la tabla "Sintonía" de `articulo/generado/resultados.md`.
💬 *"Con el criterio de docs/05_control.md §5.5 (menor IAE, saturación < 20 %, cruces ≤ 2), ¿qué
variante elijo? Escríbeme el `sintonia.json`."* → guárdalo en
`datos/identificacion_acrilico_20_40/control/sintonia.json`.

## 4. Lazo abierto vs. PID (requisito §2.6)

```
python banco.py control --final --listar
python banco.py control --final
```

📸 Captura: una gráfica de lazo abierto (`LA_...png`) y la tabla "Comparación final" de
`resultados.md` (corre `articulo/compilar.sh` antes).
💬 *"¿Todas las condiciones tienen 3/3 y el PID sigue mejor la rampa que el lazo abierto?"*

## 5. Puntos extra

Si en el paso 3 las ganancias cambiaron, agrega `--kp … --ki … --kd …` a estos comandos.

| Extra | Comando (×3) |
|---|---|
| Periodos | `python banco.py control --etiqueta ts40 --periodo 40` |
| Regiones | `python banco.py control --etiqueta reg --regiones` |
| Perturbación | `python banco.py control --etiqueta pert --perturbacion 2` |
| Antibloqueo | `python banco.py control --etiqueta ab --motor 25 --rampa 2500 --max-freno 159 --antibloqueo` y lo mismo sin `--antibloqueo` con `--etiqueta ab_no` |
| Predicción (×1) | `python banco.py predecir --archivo datos/identificacion_acrilico_20_40/control/<un LA_...>.csv` |

📸 Captura: la gráfica y las últimas líneas de un ensayo de cada mejora, y la tabla "Mejoras" de
`resultados.md` (después de `articulo/compilar.sh`).
💬 *"Revisa cada mejora: ¿regiones cambia de región y baja el error?, ¿la perturbación muestra error
máximo y recuperación?, ¿el antibloqueo se activó en `ab` y no en `ab_no`?, ¿la predicción da un RMSE
parecido al 9 % del modelo? Compáralo con lo que predice docs/interno/guia_banco.md, sección
'Qué esperar'."*

## 6. Guardar

```
articulo/compilar.sh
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
