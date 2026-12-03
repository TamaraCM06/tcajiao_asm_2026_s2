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


def test_muestreo_congela_ganancias_y_alterna_tres_repeticiones(control, modelo, monkeypatch, tmp_path):
    from collections import Counter
    monkeypatch.setattr(control, 'RAIZ', tmp_path)
    fuente = tmp_path / 'datos' / CAMPANA / 'control/lotes/final/sintonia.json'
    fuente.parent.mkdir(parents=True)
    ganancias = dict(kp=.00347449, ki=.000209939, kd=0)
    fuente.write_text(json.dumps({'ganancias_finales': ganancias}))
    args = argumentos(control, '--muestreo', '--lote', 'muestreo', '--ganancias-de', 'final')
    cfg = control.configuraciones_muestreo(args, modelo)
    assert [a.periodo for a in cfg.values()] == [20, 40]
    for a in cfg.values():
        assert (a.kp, a.ki, a.kd) == tuple(ganancias.values())
        assert (a.motor, a.rampa, a.max_freno) == (35, 600, 155)
    assert control.directorio_salida(cfg['TS40'], 'PID').parts[-2:] == ('periodos', 'TS40')
    args.puerto = 'doble'
    monkeypatch.setattr(control, 'cobertura', lambda *a: {'TS20': [], 'TS40': []})
    orden = []
    monkeypatch.setattr(control, 'ejecutar', lambda a, m: orden.append(a.caso_muestreo) or 0)
    assert control.campana_muestreo(args, modelo) == 0
    assert orden == ['TS20', 'TS40', 'TS40', 'TS20', 'TS20', 'TS40']
    assert Counter(orden) == {'TS20': 3, 'TS40': 3}
    plan = tmp_path / 'datos' / CAMPANA / 'control/lotes/muestreo/plan_muestreo.json'
    antes = plan.read_bytes()
    fuente.write_text(json.dumps({'ganancias_finales': dict(kp=.01, ki=0, kd=0)}))
    assert control.configuraciones_muestreo(args, modelo)['TS20'].kp == ganancias['kp']
    assert plan.read_bytes() == antes
    cambiado = json.loads(json.dumps(modelo))
    cambiado['fecha'] = 'otro modelo'
    with pytest.raises(ValueError, match='modelo'):
        control.configuraciones_muestreo(args, cambiado)


def test_muestreo_listar_no_crea_datos_y_reanuda_pendientes(control, modelo, monkeypatch, tmp_path):
    monkeypatch.setattr(control, 'RAIZ', tmp_path)
    fuente = tmp_path / 'datos' / CAMPANA / 'control/lotes/final/sintonia.json'
    fuente.parent.mkdir(parents=True)
    fuente.write_text(json.dumps({'ganancias_finales': dict(kp=.003, ki=.0002, kd=0)}))
    args = argumentos(control, '--muestreo', '--lote', 'nuevo', '--ganancias-de', 'final', '--listar')
    monkeypatch.setattr(control, 'cobertura', lambda *a: {'TS20': ['a', 'b'], 'TS40': []})
    assert control.campana_muestreo(args, modelo) == 0
    assert not (fuente.parent.parent / 'nuevo').exists()
    orden = []
    monkeypatch.setattr(control, 'ejecutar', lambda a, m: orden.append(a.caso_muestreo) or 0)
    args.listar, args.puerto = False, 'doble'
    assert control.campana_muestreo(args, modelo) == 0
    assert orden.count('TS20') == 1 and orden.count('TS40') == 3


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
    fila = next(l for l in (salida / 'resultados.md').read_text().splitlines() if l.startswith('| Ts 20 ms'))
    assert fila.split('|')[2].strip() == '1'  # BASE elegida, no ganancias originales del modelo


def test_reporte_muestreo_separa_lotes_y_descarta_otras_ganancias(control, modelo, monkeypatch, tmp_path):
    import csv
    import sys
    monkeypatch.setattr(control, 'RAIZ', tmp_path)
    monkeypatch.setitem(sys.modules, 'control_pid', control)
    campana = tmp_path / 'datos' / CAMPANA
    (campana / 'control/lotes/final').mkdir(parents=True)
    (campana / 'niveles.json').write_bytes((RAIZ / 'datos' / CAMPANA / 'niveles.json').read_bytes())
    (campana / 'control/lotes/final/sintonia.json').write_text(json.dumps(
        {'ganancias_finales': dict(kp=.00347449, ki=.000209939, kd=0)}))
    args = argumentos(control, '--muestreo', '--lote', 'periodos', '--ganancias-de', 'final')
    control.preparar_muestreo(args, modelo, guardar=True)
    originales = RAIZ / 'datos' / CAMPANA / 'control'
    muestra = next(originales.rglob('PID_m35_20261130_230152_069098.json'))
    for caso, cfg in control.configuraciones_muestreo(args, modelo).items():
        target = control.directorio_salida(cfg, 'PID') / f'PID_{caso}.json'
        target.parent.mkdir(parents=True)
        meta = json.loads(muestra.read_text())
        meta.update(parametros=vars(cfg), perfil=control.preparar(modelo, cfg))
        target.write_text(json.dumps(meta))
        with muestra.with_suffix('.csv').open() as entrada, target.with_suffix('.csv').open('w', newline='') as salida:
            lector = csv.DictReader(entrada)
            escritor = csv.DictWriter(salida, fieldnames=lector.fieldnames)
            escritor.writeheader()
            for fila in lector:
                fila['tiempo_ms'] = str(float(fila['tiempo_ms']) * cfg.periodo / 20)
                escritor.writerow(fila)
        incorrecta = target.with_name(f'PID_{caso}_otra_ganancia.json')
        meta['perfil']['kp'] *= 2
        incorrecta.write_text(json.dumps(meta))
        incorrecta.with_suffix('.csv').write_bytes(target.with_suffix('.csv').read_bytes())
    cfgs = control.configuraciones_muestreo(args, modelo)
    assert all(len(v) == 1 for v in control.cobertura(args, modelo, cfgs).values())
    assert not any(control.cobertura(args, modelo).values())
    spec = importlib.util.spec_from_file_location('gen_muestreo', RAIZ / 'articulo/generar.py')
    generar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generar)
    salida = tmp_path / 'generado'
    salida.mkdir()
    monkeypatch.setattr(generar, 'GEN', salida)
    generar.resultados(campana, modelo, .063, lote='final', lote_muestreo='periodos')
    texto = (salida / 'resultados.md').read_text().split('## Comparación de periodos')[1]
    assert '| 20 | 1 |' in texto and '| 40 | 1 |' in texto


def test_comparacion_regiones_respeta_plan_y_referencias(control, modelo, monkeypatch, tmp_path):
    import csv
    import hashlib
    import sys
    monkeypatch.setattr(control, 'RAIZ', tmp_path)
    monkeypatch.setitem(sys.modules, 'control_pid', control)
    campana = tmp_path / 'datos' / CAMPANA
    (campana / 'modelo').mkdir(parents=True)
    modelo_json = campana / 'modelo/modelo.json'
    modelo_json.write_text(json.dumps(modelo))
    muestra = next((RAIZ / 'datos' / CAMPANA / 'control').rglob('PID_m35_20261130_230152_069098.json'))
    meta = json.loads(muestra.read_text())
    fuente = campana / 'control/referencia.json'
    fuente.parent.mkdir()
    fuente.write_bytes(muestra.read_bytes())
    fuente.with_suffix('.csv').write_bytes(muestra.with_suffix('.csv').read_bytes())
    lote = campana / 'control/lotes/reg'
    lote.mkdir(parents=True)
    mejoras = {'regiones': {'kp': .012, 'ki': .001, 'umbral_rpm': 1380, 'histeresis': .05}}
    plan = dict(sha256_modelo=hashlib.sha256(modelo_json.read_bytes()).hexdigest(),
                perfil=meta['perfil'], mejoras=mejoras,
                referencias_fijas=[dict(json='referencia.json',
                    sha256_json=hashlib.sha256(fuente.read_bytes()).hexdigest(),
                    sha256_csv=hashlib.sha256(fuente.with_suffix('.csv').read_bytes()).hexdigest())])
    (lote / 'plan_regiones.json').write_text(json.dumps(plan))
    meta['mejoras'] = mejoras
    (lote / 'PID_valido.json').write_text(json.dumps(meta))
    with muestra.with_suffix('.csv').open() as f:
        lector = csv.DictReader(f)
        campos = list(lector.fieldnames) + ['region', 'perturbacion_deg', 'antibloqueo']
        filas = [dict(r, region=int(15 <= i < 30), perturbacion_deg=0, antibloqueo=0)
                 for i, r in enumerate(lector)]
    with (lote / 'PID_valido.csv').open('w', newline='') as f:
        escritor = csv.DictWriter(f, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(filas)
    meta['perfil']['kp'] *= 2
    (lote / 'PID_otra_ganancia.json').write_text(json.dumps(meta))
    (lote / 'PID_otra_ganancia.csv').write_bytes((lote / 'PID_valido.csv').read_bytes())
    spec = importlib.util.spec_from_file_location('gen_reg', RAIZ / 'articulo/generar.py')
    generar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generar)
    comparacion = generar.comparar_regiones(campana, modelo, .063, 'reg')
    assert comparacion['fijo']['n'] == comparacion['regiones']['n'] == 1
    assert comparacion['ensayos'][0]['conmutaciones'] == 1
    fuente.with_suffix('.csv').write_text('datos cambiados')
    with pytest.raises(ValueError, match='referencia'):
        generar.comparar_regiones(campana, modelo, .063, 'reg')


def test_articulo_perturbacion_no_confunde_retorno_con_error_cero(control, modelo, monkeypatch, tmp_path):
    import shutil
    import sys
    monkeypatch.setattr(control, 'RAIZ', tmp_path)
    monkeypatch.setitem(sys.modules, 'control_pid', control)
    campana = tmp_path / 'datos' / CAMPANA
    origen = RAIZ / 'datos' / CAMPANA
    lote = 'perturbacion2_repeticion_20261202'
    plan = json.loads((origen / 'control/lotes' / lote / 'plan_perturbacion.json').read_text())
    rutas = [Path('modelo/modelo.json'), Path('control') / plan['origen_ganancias'],
             Path('control/lotes') / lote / 'plan_perturbacion.json']
    for ref in plan['referencias_fijas']:
        rutas.extend([Path('control') / ref['json'], Path('control') / ref['json'].replace('.json', '.csv')])
    captura = next((origen / 'control/lotes' / lote).rglob('*fca9ddb9.json'))
    rutas.extend([captura.relative_to(origen), captura.with_suffix('.csv').relative_to(origen)])
    for ruta in rutas:
        (campana / ruta).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origen / ruta, campana / ruta)
    # Un ensayo de otro perfil no debe contaminar el resumen del lote.
    ajeno = json.loads(captura.read_text())
    ajeno['perfil']['kp'] *= 2
    destino = campana / captura.relative_to(origen)
    destino.with_name('PID_ajeno.json').write_text(json.dumps(ajeno))
    shutil.copyfile(destino.with_suffix('.csv'), destino.with_name('PID_ajeno.csv'))
    spec = importlib.util.spec_from_file_location('gen_pert', RAIZ / 'articulo/generar.py')
    generar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generar)
    r = generar.comparar_perturbacion(campana, modelo, .06253401490666904, lote)
    assert r['fijo']['n'] == 3 and r['perturbacion']['n'] == 1
    ensayo = r['ensayos'][0]
    assert ensayo['error_previo'] == pytest.approx(-118.08448)
    assert ensayo['tiempo_recuperacion'] == pytest.approx(.040001)
    assert ensayo['fuera_tras_retorno'] == 2  # retorno de cinco muestras, luego vuelve a salir
    assert ensayo['sesgo_posterior'] == pytest.approx(-129.783362637)
    # Las referencias son evidencia congelada, no cualquier captura disponible.
    referencia = campana / 'control' / plan['referencias_fijas'][0]['json']
    referencia.with_suffix('.csv').write_text('cambiado')
    with pytest.raises(ValueError, match='referencia'):
        generar.comparar_perturbacion(campana, modelo, .06253401490666904, lote)


def test_articulo_antibloqueo_compara_mismo_perfil_y_verifica_liberacion(control, modelo, monkeypatch, tmp_path):
    import csv
    import shutil
    import sys
    monkeypatch.setattr(control, 'RAIZ', tmp_path)
    monkeypatch.setitem(sys.modules, 'control_pid', control)
    origen = RAIZ / 'datos' / CAMPANA
    campana = tmp_path / 'datos' / CAMPANA
    lote = 'antibloqueo_rampa600_20261202'
    origen_lote = origen / 'control/lotes' / lote
    rutas = [Path('modelo/modelo.json'), Path('control/lotes/entrega_20261202/sintonia.json'),
             Path('control/lotes') / lote / 'plan_antibloqueo.json']
    activado = next(origen_lote.rglob('*6f0346ac.json'))
    desactivado = next(origen_lote.rglob('*7a3a5bb3.json'))
    for p in (activado, desactivado):
        rutas += [p.relative_to(origen), p.with_suffix('.csv').relative_to(origen)]
    for ruta in rutas:
        (campana / ruta).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origen / ruta, campana / ruta)
    spec = importlib.util.spec_from_file_location('gen_ab', RAIZ / 'articulo/generar.py')
    generar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generar)
    r = generar.comparar_antibloqueo(campana, modelo, .06253401490666904, lote)
    assert r['activado']['n'] == r['desactivado']['n'] == 1
    assert r['activado']['activaciones'][0] == 1
    assert r['desactivado']['activaciones'][0] == 0
    evento = r['disparos'][0]
    assert evento['desaceleracion'] > evento['umbral']
    assert evento['duracion_ms'] == pytest.approx(159.993)
    assert evento['reanudacion'] is True
    # Una bandera activa sin orden de liberar debe impedir un informe de éxito.
    csv_activado = campana / activado.with_suffix('.csv').relative_to(origen)
    with csv_activado.open() as f:
        lector = csv.DictReader(f)
        campos = lector.fieldnames
        filas = list(lector)
    next(f for f in filas if f['antibloqueo'] == '1')['freno_deg'] = '140'
    with csv_activado.open('w', newline='') as f:
        escritor = csv.DictWriter(f, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(filas)
    with pytest.raises(ValueError, match='liberacion'):
        generar.comparar_antibloqueo(campana, modelo, .06253401490666904, lote)
