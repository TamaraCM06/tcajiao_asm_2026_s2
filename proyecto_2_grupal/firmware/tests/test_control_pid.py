"""Regresion del contrato serial del ensayo PID, sin placa."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def control():
    ruta=Path(__file__).resolve().parents[2]/'herramientas/control_pid.py'
    spec=importlib.util.spec_from_file_location('control_pid',ruta)
    modulo=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class Placa:
    def __init__(self,mensajes):
        self.mensajes=iter(mensajes)
        self.ordenes=[]

    def enviar(self,texto):
        self.ordenes.append(texto)

    def linea(self):
        return 'json',next(self.mensajes)


def test_freno_se_confirma_con_evento_del_angulo_solicitado(control):
    placa=Placa([
        {'tipo':'ok','comando':'CONFIG'},
        {'tipo':'evento','evento':'freno','valor':152},
        {'tipo':'evento','evento':'freno','valor':90},
    ])
    r=control.confirmar_comando(placa,'FRENO 90')
    assert r['valor']==90
    assert placa.ordenes==['FRENO 90']


def test_pid_no_acepta_ack_de_otra_orden(control):
    placa=Placa([{'tipo':'ok','comando':'STOP'}, {'tipo':'ok','comando':'PID_CONFIG'}])
    assert control.confirmar_comando(placa,'PID 0.01 0.001 0')['comando']=='PID_CONFIG'


def test_error_del_actuador_no_se_oculta_como_timeout(control):
    placa=Placa([{'tipo':'error','motivo':'mando_rechazado'}])
    with pytest.raises(RuntimeError,match='mando_rechazado'):
        control.confirmar_comando(placa,'FRENO 90')


def test_resincronizar_stop_ignora_solo_delimitacion_y_verifica_estado(control):
    placa=Placa([
        {'tipo':'error','motivo':'comando_invalido'},
        {'tipo':'ok','comando':'STOP'},
        {'tipo':'estado','hardware_listo':True,'motor_porcentaje':0,'acelerando':False,'registrando':False},
    ])
    placa.esperar=lambda tipo,segundos: placa.linea()[1]
    assert control.sincronizar_parada(placa)['motor_porcentaje']==0
    assert placa.ordenes==['\nSTOP','STATUS']


def test_fila_nan_de_sensor_no_es_corrupcion_de_formato(control):
    fila=control.leer_fila('20,90,nan,1200,nan,0,0',0)
    assert fila[0]==20
    with pytest.raises(ValueError):
        control.leer_fila('texto que no es una fila CSV')
    with pytest.raises(ValueError,match='fuera de orden'):
        control.leer_fila('20,133,1200,1200,0,0.1,0',20)


# --- Regresion con los datos reales y mejoras (docs/05_control.md §5.5-5.8) ---

import json  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
CAMPANA = 'identificacion_acrilico_20_40'


@pytest.fixture
def modelo():
    return json.loads((RAIZ / 'datos' / CAMPANA / 'modelo/modelo.json').read_text(encoding='utf-8'))


def argumentos(control, *extra):
    return control.argumentos().parse_args(['--nombre', CAMPANA, *extra])


def test_perfil_reproduce_el_de_una_captura_real_del_caso_a(control, modelo):
    """Mismas claves y valores que el perfil guardado: si cambian, las capturas dejan de contar."""
    guardado = json.loads(next((RAIZ / 'datos' / CAMPANA / 'control').rglob('PID_m35_20261130_202202_190141.json'))
                          .read_text(encoding='utf-8'))['perfil']
    perfil = control.preparar(modelo, argumentos(control, '--motor', '35', '--rampa', '600'))
    assert set(perfil) == set(guardado)
    for clave in perfil:
        if clave != 'puntos':
            assert perfil[clave] == pytest.approx(guardado[clave], rel=1e-12)
    assert np.allclose(perfil['puntos'], guardado['puntos'], rtol=1e-12, atol=0)


def test_cobertura_de_las_campanas_existentes(control, modelo):
    args = argumentos(control)
    casos = control.cobertura(args, modelo)
    assert all(len(casos[c]) >= 2 for c in 'ABCDEF')
    assert any('PID_m35_20261130_202202_190141.json' in ruta for ruta in casos['A'])
    estudio = control.cobertura(args, modelo, control.configuraciones_estudio(args, modelo))
    assert len(estudio['BASE']) >= 2
    # Nuevas sesiones pueden añadir capturas; el ensayo historico debe seguir contando.
    assert any('PID_m35_20261130_230152_069098.json' in ruta for ruta in estudio['BASE'])


def test_limite_de_motor_de_la_identificacion(control, modelo):
    with pytest.raises(ValueError, match='40'):
        control.preparar(modelo, argumentos(control, '--motor', '45'))


def test_fila_de_diez_columnas(control):
    fila = control.leer_fila('20,140,1200,1180,20,0.2,0,1,5,0', 0)
    assert fila[7:] == [1, 5, 0]
    with pytest.raises(ValueError, match='Region'):
        control.leer_fila('40,140,1200,1180,20,0.2,0,2,5,0', 20)
    with pytest.raises(ValueError, match='columnas'):
        control.leer_fila('40,140,1200,1180,20,0.2,0,1', 20)


def test_comandos_de_mejoras(control, modelo):
    args = argumentos(control, '--regiones', '--perturbacion', '4', '--antibloqueo')  # 155 + 4 <= 159
    perfil = control.preparar(modelo, args)
    ordenes = control.comandos_mejoras(control.mejoras(modelo, args, perfil))
    assert ordenes[0].startswith('PIDG ') and ordenes[0].endswith(' 1380.2865')
    assert ordenes[1] == 'PIDX 4 1000'
    assert ordenes[2].startswith('PIDA 2.65') and ' 5 ' in ordenes[2]
    with pytest.raises(ValueError, match='159'):
        exceso = argumentos(control, '--perturbacion', '5', '--max-freno', '157')
        control.mejoras(modelo, exceso, control.preparar(modelo, exceso))
    assert control.comandos_mejoras({}) == []


def simular(control, modelo, *extra):
    args = argumentos(control, '--simular', *extra)
    perfil = control.preparar(modelo, args)
    modelo['_campana'] = CAMPANA
    return np.array(control.simular(modelo, perfil, args.motor, control.mejoras(modelo, args, perfil)))


def test_simulacion_reproduce_las_mejoras(control, modelo):
    base = simular(control, modelo)
    assert base.shape[1] == 10 and not base[:, 7:].any()
    regiones = simular(control, modelo, '--regiones')
    activo = regiones[:, 5] > 0
    assert regiones[activo, 7][0] == 1 and regiones[activo, 7][-1] == 0
    # +5 grados exige --max-freno 154 para no pasar de 159 (maximo ensayado, el montaje prensa el disco).
    perturbada = simular(control, modelo, '--perturbacion', '5', '--max-freno', '154')
    t = perturbada[:, 0] / 1000
    inicio = t[np.flatnonzero(perturbada[:, 5] > 0)[0]]
    assert not perturbada[t < inicio + 0.99, 8].any()
    assert (perturbada[(t >= inicio + 1.0) & (perturbada[:, 5] > 0), 8] == 5).all()
    # La planta simulada nunca decelera mas de lo que el modelo explica: sin falsos positivos.
    assert not simular(control, modelo, '--antibloqueo')[:, 9].any()


def test_final_exige_ganancias(control, modelo, monkeypatch, tmp_path):
    monkeypatch.setattr(control, 'RAIZ', tmp_path)
    with pytest.raises(ValueError, match='sintonia.json'):
        control.ganancias_finales(argumentos(control))
    assert control.ganancias_finales(argumentos(control, '--kp', '0.003', '--ki', '0.0002', '--kd', '0')) == \
        dict(kp=0.003, ki=0.0002, kd=0.0)


def test_lotes_no_mezclan_capturas_y_conservan_rutas_relativas(control, modelo, monkeypatch, tmp_path):
    """Un lote nuevo empieza en cero aunque existan ensayos con las mismas ganancias."""
    original = next((RAIZ / 'datos' / CAMPANA / 'control').rglob('PID_m35_20261130_202202_190141.json'))
    root = tmp_path / 'datos' / CAMPANA / 'control'
    for sub in ('historico/20261130/diseno', 'lotes/uno/sintonia/DISEÑO', 'lotes/dos/sintonia/DISEÑO',
                'historico/20261202/intervencion_manual'):
        target = root / sub / original.name
        target.parent.mkdir(parents=True)
        target.write_bytes(original.read_bytes())
        target.with_suffix('.csv').write_bytes(original.with_suffix('.csv').read_bytes())
    monkeypatch.setattr(control, 'RAIZ', tmp_path)
    args = argumentos(control, '--lote', 'uno')
    hechas = control.cobertura(args, modelo)['A']
    assert hechas == [f'lotes/uno/sintonia/DISEÑO/{original.name}']
    assert len(control.cobertura(argumentos(control), modelo)['A']) == 1


def test_estudio_tres_repeticiones_reanuda_sin_repetir_completadas(control, modelo, monkeypatch):
    args = argumentos(control, '--estudio', '--lote', 'nuevo', '--repeticiones', '3')
    iniciales = {'BASE': ['a', 'b', 'c'], 'I0': ['a'], 'I4': [], 'D1': [], 'D3': []}
    monkeypatch.setattr(control, 'cobertura', lambda *a: {k: list(v) for k, v in iniciales.items()})
    ejecutadas = []
    monkeypatch.setattr(control, 'ejecutar', lambda a, m: ejecutadas.append((a.caso_estudio, a.lote)) or 0)
    args.puerto = 'doble'
    assert control.campana_estudio(args, modelo) == 0
    from collections import Counter
    assert Counter(c for c, _ in ejecutadas) == {'I0': 2, 'I4': 3, 'D1': 3, 'D3': 3}
    assert all(lote == 'nuevo' for _, lote in ejecutadas)
    assert [c for c, _ in ejecutadas[:4]] == ['I4', 'D1', 'D3', 'D3']


def test_salida_por_lote_y_variante_y_ganancias_finales(control, monkeypatch, tmp_path):
    monkeypatch.setattr(control, 'RAIZ', tmp_path)
    args = argumentos(control, '--estudio', '--lote', 'nuevo')
    args.caso_estudio = 'I4'
    root = tmp_path / 'datos' / CAMPANA / 'control'
    assert control.directorio_salida(args, 'PID') == root / 'lotes/nuevo/sintonia/I4'
    args.final, args.estudio = True, False
    assert control.directorio_salida(args, 'LA') == root / 'lotes/nuevo/comparacion/LA_m35'
    (root / 'lotes/nuevo').mkdir(parents=True)
    (root / 'lotes/nuevo/sintonia.json').write_text(json.dumps({'ganancias_finales': dict(kp=.003, ki=0, kd=0)}))
    assert control.ganancias_finales(args) == dict(kp=.003, ki=0, kd=0)


@pytest.mark.parametrize('lote', ['../otro', '/tmp/otro', 'uno/dos', '..', ''])
def test_lote_no_permite_salir_de_su_carpeta(control, lote):
    with pytest.raises(SystemExit):
        argumentos(control, '--lote', lote)


def test_resultados_del_articulo_solo_cuentan_el_lote_elegido(control, modelo, monkeypatch, tmp_path):
    import sys
    campana = tmp_path / 'datos' / CAMPANA
    (campana / 'control').mkdir(parents=True)
    (campana / 'niveles.json').write_bytes((RAIZ / 'datos' / CAMPANA / 'niveles.json').read_bytes())
    original = next((RAIZ / 'datos' / CAMPANA / 'control').rglob('PID_m35_20261130_230152_069098.json'))
    for sub in ('historico/20261130/sintonia/BASE', 'lotes/nuevo/sintonia/BASE'):
        target = campana / 'control' / sub / original.name
        target.parent.mkdir(parents=True)
        target.write_bytes(original.read_bytes())
        target.with_suffix('.csv').write_bytes(original.with_suffix('.csv').read_bytes())
    monkeypatch.setattr(control, 'RAIZ', tmp_path)
    monkeypatch.setitem(sys.modules, 'control_pid', control)
    spec = importlib.util.spec_from_file_location('generar_articulo', RAIZ / 'articulo/generar.py')
    generar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generar)
    salida = tmp_path / 'generado'
    salida.mkdir()
    monkeypatch.setattr(generar, 'GEN', salida)
    generar.resultados(campana, modelo, .063, lote='nuevo')
    texto = (salida / 'resultados.md').read_text()
    fila = next(l for l in texto.splitlines() if l.startswith('| BASE |'))
    assert fila.split('|')[5].strip() == '1'
    assert 'Ámbito: lote `nuevo`' in texto
    generar.resultados(campana, modelo, .063, lote='vacio')
    assert not (salida / 'tabla_sintonia.tex').exists()
    abierto = campana / 'control/lotes/nuevo/LA.csv'
    abierto.write_text('tiempo_ms,freno_deg,velocidad_rpm\n' + ''.join(
        f'{k*20},{90 if k < 15 else 137.4},{max(0,1200-15*k)}\n' for k in range(100)))
    perfil = json.loads(original.read_text())['perfil']
    (abierto.parent / 'sintonia.json').write_text(json.dumps(
        {'ganancias_finales': {k: perfil[k] for k in ('kp', 'ki', 'kd')}}))
    monkeypatch.setattr(control, 'cobertura_lazo_abierto', lambda *a: ['lotes/nuevo/LA.json'])
    generar.resultados(campana, modelo, .063, lote='nuevo')
    tabla = (salida / 'tabla_final.tex').read_text()
    assert 'PID 35 \\%' in tabla and 'LA 25 \\%' in tabla
    m = generar.Macros()
    generar.resultados(campana, modelo, .063, lote='nuevo', macros=m)
    assert any('\\cmpPidAltoW' in l for l in m.lineas)
    assert any('\\sinBaseIae' in l for l in m.lineas)
    # Contraste independiente con el estado discreto [velocidad, desaceleracion, integral].
    import math
    b, tau, ts = perfil['b'], modelo['freno']['tau_s'], perfil['ts']
    dmax = perfil['dmax'] * control.RAD
    e1, e2 = math.exp(-b * ts), math.exp(-ts / tau)
    a12 = (e2 - e1) / (1 / tau - b)
    b1 = -dmax * ((1 - e1) / b - (e1 - e2) / (1 / tau - b))
    b2 = dmax * (1 - e2)
    efectivo = perfil['kp'] - b / dmax
    matriz = np.array([[e1 + b1 * efectivo, a12, b1],
                       [b2 * efectivo, e2, b2], [perfil['ki'] * ts, 0, 1]])
    polos = generar.polos_pi_con_anticipacion(perfil, tau)
    assert np.allclose(np.poly(polos), np.poly(np.linalg.eigvals(matriz)), rtol=1e-9)
    figuras = []
    monkeypatch.setattr(generar.plt.Figure, 'savefig', lambda fig, *a, **kw: figuras.append(fig))
    pid = campana / 'control/lotes/nuevo/sintonia/BASE' / original.with_suffix('.csv').name
    generar.figura_final({35: ([pid], [abierto]), 25: ([pid], [abierto])}, .063)
    for ax in figuras[-1].axes:
        etiquetas = {line.get_label() for line in ax.lines}
        assert 'Ref. PID' in etiquetas and 'Ref. LA' in etiquetas
