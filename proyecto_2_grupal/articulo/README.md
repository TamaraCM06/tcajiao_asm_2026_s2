# Artículo IEEE del Proyecto 2

Documento LaTeX (IEEEtran, dos columnas, ≤ 4 páginas con referencias, abstract en inglés). Es la
versión condensada; la documentación completa está en `docs/04_modelo.md` (modelo) y
`docs/05_control.md` (control). El contexto de materiales y fijación aportado por el grupo ya está
integrado, con dimensiones nominales y límites de las protecciones documentadas. La fotografía
del montaje está incorporada.

Las tablas y figuras de resultados se incluyen desde `generado/`. Las fuentes conservan
recuadros de reserva como alternativa si falta un archivo generado; no son pendientes activos
cuando la tabla o figura existe. El PDF de entrega debe carecer de recuadros **PENDIENTE** o
**CONTEXTO**, citas indefinidas y referencias `??`, y conservar el máximo de cuatro páginas.

```bash
./compilar.sh            # datos -> generado/ -> articulo.pdf
LOTE=entrega_20261202 ./compilar.sh  # tablas solo del lote elegido
MUESTREO=muestreo_20261202 ./compilar.sh  # añade el lote del extra 20/40 ms
MUESTREO=muestreo_20261202 REGIONES=regiones_20261202 ./compilar.sh  # añade comparación por regiones
PERTURBACIONES="perturbacion2_repeticion_20261202 perturbacion3_20261202" ./compilar.sh  # sustituye los lotes de perturbación
ANTIBLOQUEO=antibloqueo_rampa600_20261202 ./compilar.sh  # sustituye la comparación activado/desactivado
./compilar.sh --solo-tex # solo LaTeX
./compilar.sh --limpiar
PID=PID_m35_20261130_202202_190141 ./compilar.sh   # elegir el ensayo PID de la Sección VI
```

**Los resultados numéricos se derivan de los datos.** Las dimensiones nominales y los materiales
proceden del contexto del grupo, descrito en `docs/01_conexiones.md`. `generar.py` lee la campaña
(`datos/identificacion_acrilico_20_40/`: `indice.csv`, `niveles.json`, `modelo/`, `control/`) y
escribe en `generado/` las macros (`valores.tex`), las tablas y las figuras. Si cambian los datos,
se recompila y el texto se actualiza solo. Una cifra nueva en el texto requiere una macro nueva en
`generar.py`. Necesita Python con numpy y matplotlib (`compilar.sh` usa el de ESP-IDF si existe),
`rsvg-convert`, `pdflatex`, `bibtex`, IEEEtran, TikZ y `newunicodechar`. Los auxiliares quedan en
`../salidas/articulo/`; `generado/` y `articulo.pdf` se versionan para compilar sin Python.

| Ruta | Contenido |
|---|---|
| `articulo.tex` | Preámbulo, título, autores y orden de secciones |
| `secciones/00_resumen.tex` | Abstract en inglés (150-250 palabras) y keywords (≤ 6) |
| `secciones/01_introduccion.tex` | Contexto, alcance (no es un ABS) y organización |
| `secciones/02_marco_teorico.tex` | Revisión literaria (§2.1, ≤ 1 página), reescrita desde la Tarea 2 |
| `secciones/03_planta.tex` | §2.2: componentes, conexiones, mesetas, repetibilidad |
| `secciones/04_modelo.tex` | §2.3: ensayos, modelo, validación, polos y ceros, muestreo |
| `secciones/05_controlador.tex` | §2.4: lazo, ley de control, discretización, polos del lazo cerrado |
| `secciones/06_sintonia.tex` | §2.5: primer ensayo PID y sintonía |
| `secciones/07_experimentos.tex` | §2.6: lazo abierto vs. PID y discusión del tiempo de frenado |
| `secciones/08_conclusiones.tex` | Conclusiones y recomendaciones |
| `referencias.bib` | Bibliografía IEEE (base: `tarea_2/referencias.bib`) |
| `generar.py` | Datos → macros, tablas y figuras |
| `figuras/` | Fotografías originales del grupo y procedencia; detalle del freno en la Sección III |

Por omisión `compilar.sh` usa el lote de `lote.txt` (`entrega_20261202`).
`LOTE=otro ./compilar.sh` permite seleccionar otra sesión. El generador Python sin `--lote`
permite consultar el histórico por separado; ese histórico no alimenta las tablas finales. Las capturas movidas se
localizan por sus rutas nuevas o por su nombre original con `PID=...`. La figura inicial y las
macros históricas de diseño conservan su evidencia original. Organización y conservación: `docs/03_ejecucion.md` §3.8.

`perturbaciones.txt` selecciona por omisión los dos lotes de perturbación. `PERTURBACIONES`
permite sustituir esa lista (nombres separados por espacios). En Python se repite
`--lote-perturbacion <lote>` por cada uno. El generador verifica modelo, sintonía y referencias
por SHA256, filtra capturas por perfil y mejora, y recalcula métricas desde CSV. No mezcla las
amplitudes ni presenta el primer retorno a la banda del error previo como recuperación sostenida.
La síntesis está en la sección VII, el abstract y las conclusiones; el detalle por captura,
incluido el error previo, queda en `generado/resultados.md`.

`antibloqueo.txt` fija por omisión el lote comparativo de antibloqueo; se puede sustituir con
`ANTIBLOQUEO` o `--lote-antibloqueo` en Python. Solo se comparan capturas completas del mismo
perfil y motor previstos en el plan, verificando los hashes de modelo y sintonía. Cada bandera
de disparo se contrasta con el umbral, la orden de liberación y la reanudación registradas en CSV.
El análisis distingue respuesta del detector, seguimiento y bloqueo físico: no se presupone
una mejora por habilitarlo. `ANTIBLOQUEO=""` omite esa comparación al regenerar.
