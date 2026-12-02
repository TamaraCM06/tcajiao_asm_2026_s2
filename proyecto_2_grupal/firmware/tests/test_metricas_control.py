"""Metricas de seguimiento y parametros derivados del modelo, con CSV sinteticos y datos reales."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[2]
CAMPANA = RAIZ / 'datos/identificacion_acrilico_20_40'


def cargar_modulo(nombre):
    especificacion = importlib.util.spec_from_file_location(nombre, RAIZ / f'herramientas/{nombre}.py')
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope='module')
def met():
    return cargar_modulo('metricas_control')


@pytest.fixture(scope='module')
def der():
    return cargar_modulo('derivados_modelo')


@pytest.fixture(scope='module')
def modelo():
    return json.loads((CAMPANA / 'modelo/modelo.json').read_text(encoding='utf-8'))


def escribir_pid(ruta, velocidad, referencia, control, saturado=None, ts=0.02):
    """CSV PID de 7 columnas con el formato del firmware."""
    n = len(velocidad)
    saturado = np.zeros(n) if saturado is None else saturado
    with ruta.open('w', encoding='utf-8') as archivo:
        archivo.write('tiempo_ms,freno_deg,velocidad_rpm,referencia_rpm,error_rpm,control_norm,saturado\n')
        for k in range(n):
            archivo.write(f'{k*ts*1000:.3f},{140 if control[k] > 0 else 90},{velocidad[k]},{referencia[k]},'
                          f'{velocidad[k]-referencia[k]},{control[k]},{int(saturado[k])}\n')
    return ruta


def rampa(n, w0=1200.0, pendiente=600.0, ts=0.02):
    return np.maximum(0, w0 - pendiente * np.arange(n) * ts)


def test_rampa_perfecta_tiene_error_cero(met, tmp_path):
    ref = rampa(120)
    datos = met.cargar(escribir_pid(tmp_path / 'p.csv', ref, ref, np.full(120, 0.2)))
    m = met.metricas(datos, 0.06)
    assert m['iae'] == 0 and m['rmse'] == 0 and m['cruces'] == 0 and m['saturacion'] == 0


def test_sesgo_constante_conocido(met, tmp_path):
    ref = rampa(120)
    w = np.where(ref > 0, ref - 50, 0)
    m = met.metricas(met.cargar(escribir_pid(tmp_path / 'p.csv', w, ref, np.full(120, 0.2))), 0.06)
    assert m['sesgo'] == pytest.approx(-50) and m['rmse'] == pytest.approx(50)
    assert m['iae'] == pytest.approx(50 * m['tramo_s'] + 50 * 0.02, rel=1e-6)


def test_cruces_ignoran_ruido_dentro_de_la_banda(met, tmp_path):
    ref = rampa(100)
    pequeno = ref * (1 + np.where(np.arange(100) % 2, 0.03, -0.03))  # ruido relativo, como el medido
    grande = ref + np.where((np.arange(100) // 10) % 2, 200, -200) * (ref > 0)
    control = np.full(100, 0.2)
    assert met.metricas(met.cargar(escribir_pid(tmp_path / 'a.csv', pequeno, ref, control)), 0.06)['cruces'] == 0
    assert met.metricas(met.cargar(escribir_pid(tmp_path / 'b.csv', grande, ref, control)), 0.06)['cruces'] >= 3


def test_recuperacion_tras_escalon(met, tmp_path):
    ref = rampa(150, w0=1500)
    t = np.arange(150) * 0.02
    w = ref + np.where((t >= 1.0) & (t < 1.3), -300, 0)
    r = met.recuperacion(met.cargar(escribir_pid(tmp_path / 'p.csv', w, ref, np.full(150, 0.2))), 1000, 0.06)
    assert r['error_max_perturbacion'] == pytest.approx(300)
    assert r['tiempo_recuperacion'] == pytest.approx(0.3, abs=0.021)


def test_recuperacion_cuenta_desde_que_el_error_sale_de_la_banda(met, tmp_path):
    """Con el retardo del freno el error tarda en crecer: no se cuenta como recuperado antes de salir."""
    ref = rampa(150, w0=1500)
    t = np.arange(150) * 0.02
    rampa_error = np.clip((t - 1.0) / 0.2, 0, 1) * np.clip((1.6 - t) / 0.2, 0, 1)  # sube 0,2 s y baja en 1,6 s
    w = ref - 300 * rampa_error * (ref > 0)
    r = met.recuperacion(met.cargar(escribir_pid(tmp_path / 'p.csv', w, ref, np.full(150, 0.2))), 1000, 0.06)
    assert r['salio_de_banda'] and r['tiempo_recuperacion'] > 0.4
    sin_efecto = met.recuperacion(met.cargar(escribir_pid(tmp_path / 'q.csv', ref, ref, np.full(150, 0.2))), 1000, 0.06)
    assert not sin_efecto['salio_de_banda'] and sin_efecto['tiempo_recuperacion'] == 0


def test_lazo_abierto_calcula_referencia_desde_el_freno(met, tmp_path):
    ruta = tmp_path / 'la.csv'
    with ruta.open('w', encoding='utf-8') as archivo:
        archivo.write('tiempo_ms,freno_deg,velocidad_rpm\n')
        for k in range(60):
            archivo.write(f'{k*20},{90 if k < 15 else 137.4},{1200 - 10*k}\n')
    datos = met.cargar(ruta, rampa_rpm_s=600)
    assert datos['lazo_abierto'] and datos['referencia_rpm'][15] == 1050
    assert datos['referencia_rpm'][25] == pytest.approx(1050 - 600 * 0.2)
    with pytest.raises(ValueError, match='rampa'):
        met.cargar(ruta)


def test_metricas_reproducen_el_primer_ensayo_real(met, der):
    """Mismas cifras que el articulo para el primer ensayo con ganancias iniciales."""
    datos = met.cargar(next((CAMPANA / 'control').rglob('PID_m35_20261130_202202_190141.csv')))
    m = met.metricas(datos, der.ruido_relativo(CAMPANA))
    assert round(m['rmse'], 1) == 125.7 and round(m['iae']) == 292 and round(m['sesgo']) == -95
    assert m['saturacion'] == 0 and round(m['tiempo_frenado'], 2) == 2.70


def test_variantes_del_estudio_reproducen_lo_configurado_en_la_placa(der, modelo):
    """Las capturas guardadas se comparan con tolerancia 1e-9: la derivacion debe ser exacta."""
    variantes = {n: (kp, ki, kd) for n, kp, ki, kd in der.variantes_estudio(modelo)}
    assert variantes['BASE'] == (0.00347449, 0.000209939, 0)
    assert variantes['I0'] == (0.00347449, 0, 0)
    assert variantes['I4'] == (0.00347449, 0.000839756, 0)
    assert variantes['D1'] == (0.00347449, 0.000209939, 0.0001)
    assert variantes['D3'] == (0.00347449, 0.000209939, 0.0003)


def test_ganancias_base_y_parametros_de_mejoras(der, modelo):
    dmax, puntos = der.curva_freno(modelo, 155)
    g = der.ganancias_base(modelo, dmax, 0.02)
    assert g['kp'] == pytest.approx(0.002316326379, rel=1e-9) and g['kd'] == 0
    assert g['ki'] == pytest.approx(g['kp'] * modelo['friccion']['b_1_s'])
    assert puntos[-1] == (155, 1.0) and g['tf_s'] == pytest.approx(0.21, rel=1e-3)
    alta = der.ganancias_region_alta(modelo, dmax, 0.02)
    assert alta['kp'] / g['kp'] == pytest.approx(5.18, abs=0.01)
    assert der.umbral_regiones(modelo) == pytest.approx(1380.3, abs=0.1)
    assert der.angulo_lazo_abierto(modelo, der.meseta(CAMPANA, 35), 600) == pytest.approx(137.4, abs=0.05)
    assert der.k_antibloqueo(der.ruido_relativo(CAMPANA), 0.02) == pytest.approx(2.65, abs=0.01)
    assert der.t_liberacion_ms(modelo) == pytest.approx(143.3, abs=0.1)
    with pytest.raises(ValueError):
        der.angulo_lazo_abierto(modelo, 1000, 10000)


@pytest.mark.parametrize('archivo', ['val_alto_m40_f142_r01', 'val_alto_m40_f152_r01',
                                     'val_bajo_m20_f142_r01', 'val_bajo_m20_f152_r01'])
def test_prediccion_coincide_con_la_validacion_de_la_campana(modelo, archivo):
    """predecir.py usa la misma ecuacion que identificar_csv.m: mismo RMSE y paradas."""
    predecir = cargar_modulo('predecir')
    resultado, *_ = predecir.predecir(CAMPANA / f'validacion/{archivo}.csv', modelo)
    import csv
    with (CAMPANA / 'modelo/validacion.csv').open(encoding='utf-8') as tabla:
        esperado = next(f for f in csv.DictReader(tabla) if archivo in f['archivo'])
    assert resultado['rmse'] == pytest.approx(float(esperado['rmse']), rel=1e-6)
    assert resultado['parada_medida'] == pytest.approx(float(esperado['parada_medida']), abs=1e-6)
    assert resultado['parada_modelo'] == pytest.approx(float(esperado['parada_modelo']), abs=1e-6)
