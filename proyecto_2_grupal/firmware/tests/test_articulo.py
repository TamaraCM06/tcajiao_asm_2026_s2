"""El cierre del articulo debe funcionar tambien cuando ya no quedan pendientes."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.skipif(os.name == 'nt', reason='compilar.sh requiere bash')
def test_compilar_informa_exito_sin_pendientes(tmp_path):
    articulo = tmp_path / 'articulo'
    (articulo / 'secciones').mkdir(parents=True)
    (articulo / 'secciones/00.tex').write_text(r'\contexto{Texto del grupo}')
    fuente = Path(__file__).resolve().parents[2] / 'articulo/compilar.sh'
    shutil.copyfile(fuente, articulo / 'compilar.sh')
    binarios = tmp_path / 'bin'
    binarios.mkdir()
    programas = {
        'pdflatex': '''#!/bin/sh
for arg do
 case "$arg" in -output-directory=*) destino=${arg#*=} ;; esac
done
touch "$destino/articulo.pdf" "$destino/articulo.log"
''',
        'bibtex': '#!/bin/sh\nexit 0\n',
        'pdfinfo': '#!/bin/sh\necho "Pages: 4"\n',
    }
    for nombre, contenido in programas.items():
        ruta = binarios / nombre
        ruta.write_text(contenido)
        ruta.chmod(0o755)
    resultado = subprocess.run(['bash', str(articulo / 'compilar.sh'), '--solo-tex'],
                               env=dict(os.environ, PATH=str(binarios) + os.pathsep + os.environ['PATH']),
                               capture_output=True, text=True)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert '4 páginas' in resultado.stdout and '0 pendientes' in resultado.stdout
