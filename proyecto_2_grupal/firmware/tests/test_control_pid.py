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
