"""Regresion del contrato serial del ensayo PID, sin placa."""
import importlib.util
from pathlib import Path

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
