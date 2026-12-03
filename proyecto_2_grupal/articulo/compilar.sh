#!/usr/bin/env bash
# Regenera valores, tablas y figuras desde datos/ y compila articulo.tex -> articulo.pdf.
# Uso: ./compilar.sh            (todo)
#      ./compilar.sh --solo-tex (no vuelve a leer los datos)
#      ./compilar.sh --limpiar  (borra auxiliares y generados)
# Requiere Python con numpy y matplotlib (el de ESP-IDF sirve), rsvg-convert (librsvg) y una
# distribución TeX con pdflatex, bibtex, IEEEtran, tikz y newunicodechar. Variables: PYTHON, CAMPANA, PID.
set -euo pipefail
cd "$(dirname "$0")"

# PDF reproducibles: sin fecha de compilación incrustada, solo cambian si cambia el contenido.
export SOURCE_DATE_EPOCH=0 FORCE_SOURCE_DATE=1

AUX=../salidas/articulo
ARTICULO=$(pwd)
GEN=generado
LOTE_ARTICULO=${LOTE:-}
if [[ -z "${LOTE+x}" && -f lote.txt ]]; then
    IFS= read -r LOTE_ARTICULO < lote.txt
fi

if [[ "${1:-}" == "--limpiar" ]]; then
    rm -rf "$AUX" "$GEN"
    echo "Limpio."
    exit 0
fi

mkdir -p "$AUX" "$GEN"

buscar_python() {
    for candidato in "${PYTHON:-}" "$HOME"/.espressif/python_env/*/bin/python python3 python; do
        [[ -n "$candidato" ]] && command -v "$candidato" >/dev/null 2>&1 \
            && "$candidato" -c "import numpy, matplotlib" 2>/dev/null && { echo "$candidato"; return; }
    done
    echo "Falta un Python con numpy y matplotlib (definir PYTHON=...)" >&2
    exit 1
}

if [[ "${1:-}" != "--solo-tex" ]]; then
    lotes_perturbacion=()
    if [[ -n "${PERTURBACIONES+x}" ]]; then
        read -r -a lotes_perturbacion <<< "$PERTURBACIONES"
    elif [[ -f perturbaciones.txt ]]; then
        mapfile -t lotes_perturbacion < perturbaciones.txt
    fi
    opciones_perturbacion=()
    for lote_perturbacion in "${lotes_perturbacion[@]}"; do
        [[ -z "$lote_perturbacion" ]] || opciones_perturbacion+=(--lote-perturbacion "$lote_perturbacion")
    done
    lote_antibloqueo=${ANTIBLOQUEO:-}
    if [[ -z "${ANTIBLOQUEO+x}" && -f antibloqueo.txt ]]; then
        IFS= read -r lote_antibloqueo < antibloqueo.txt
    fi
    opciones_antibloqueo=()
    [[ -z "$lote_antibloqueo" ]] || opciones_antibloqueo+=(--lote-antibloqueo "$lote_antibloqueo")
    echo "==> Valores, tablas y figuras desde datos/"
    "$(buscar_python)" generar.py --campana "${CAMPANA:-identificacion_acrilico_20_40}" ${PID:+--pid "$PID"} ${LOTE_ARTICULO:+--lote "$LOTE_ARTICULO"} ${MUESTREO:+--lote-muestreo "$MUESTREO"} ${REGIONES:+--lote-regiones "$REGIONES"} "${opciones_perturbacion[@]}" "${opciones_antibloqueo[@]}"
    echo "==> Esquema de conexiones (SVG -> PDF)"
    rsvg-convert -f pdf -o "$GEN/conexiones.pdf" ../docs/conexiones_esp32.svg
fi

echo "==> LaTeX"
latex() { pdflatex -interaction=nonstopmode -halt-on-error -output-directory="$AUX" articulo.tex >"$AUX/pdflatex.log" \
    || { tail -n 40 "$AUX/pdflatex.log"; exit 1; }; }
latex
# bibtex no escribe en rutas con ../ (openout_any = p): se ejecuta dentro de AUX.
(cd "$AUX" && BIBINPUTS="$ARTICULO:" bibtex articulo >bibtex.log) || { cat "$AUX/bibtex.log"; exit 1; }
latex
latex

cp "$AUX/articulo.pdf" articulo.pdf
grep -E "Warning.*(undefined|Citation)" "$AUX/articulo.log" | sort -u || true
paginas=$(pdfinfo articulo.pdf 2>/dev/null | awk '/^Pages:/ {print $2}')
pendientes=$(grep -rho '\\pendiente{' secciones | wc -l || true)
contextos=$(grep -rho '\\contexto{' secciones | wc -l || true)
echo "==> articulo.pdf listo: ${paginas:-?} páginas (límite 4 con referencias), $pendientes pendientes, $contextos contextos"
