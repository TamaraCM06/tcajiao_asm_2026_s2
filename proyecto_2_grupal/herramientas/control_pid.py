#!/usr/bin/env python3
"""Ensayo PID real, lazo abierto o simulacion con el modelo identificado (docs/05_control.md).

--simular no activa hardware. Las campanas (--pendientes, --estudio, --final) se reanudan con el
mismo comando y solo cuentan capturas completas con el mismo modelo, perfil y sin mejoras activas.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import derivados_modelo as der  # noqa: E402
import metricas_control as met  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
RAD = der.RAD
CAMPOS = met.COLUMNAS_PID                         # capturas anteriores a las mejoras
CAMPOS_MEJORAS = CAMPOS + met.COLUMNAS_MEJORAS    # firmware actual
MOTOR_MAXIMO = 40.0                               # maximo de la identificacion (docs/05 §5.3)
ESPERA_FRENO_MS = 300
# Casos A-F (docs/05 §5.5): (caso, motor %, rampa RPM/s, periodo ms).
CASOS = [('A', 35, 600, 20), ('B', 35, 450, 20), ('C', 35, 900, 20),
         ('D', 30, 600, 20), ('E', 25, 600, 20), ('F', 35, 600, 40)]
# Comparacion final (docs/05 §5.5): lazo abierto y PID a dos velocidades, tres repeticiones.
FINAL_MOTORES = (35, 25)
FINAL_RAMPA = 600
FINAL_REPETICIONES = 3
ORDENES_PID = ('PID', 'PIDM', 'PIDR', 'PIDF', 'PIDP', 'PIDG', 'PIDX', 'PIDA')


def preparar(modelo, args):
    """Perfil que se configura en la placa. Sus claves no cambian: cobertura() las compara."""
    if modelo.get('version') != 2:
        raise ValueError('Primero regenera el modelo: python banco.py modelo --nombre ' + args.nombre)
    for valor in (args.motor, args.rampa, args.max_freno):
        if not math.isfinite(valor):
            raise ValueError('Los parametros deben ser finitos')
    dmax, puntos = der.curva_freno(modelo, args.max_freno)
    if not 0 < args.motor <= MOTOR_MAXIMO or not 10 <= args.periodo <= 100 or not args.rampa > 0:
        raise ValueError(f'Motor mayor que 0 y hasta {MOTOR_MAXIMO:g} %, periodo 10..100 ms y rampa positiva')
    base = der.ganancias_base(modelo, dmax, args.periodo / 1000)
    kp = base['kp'] if args.kp is None else args.kp
    ki = kp * modelo['friccion']['b_1_s'] if args.ki is None else args.ki
    kd = base['kd'] if args.kd is None else args.kd
    if not all(math.isfinite(x) and x >= 0 for x in (kp, ki, kd)) or kp + ki + kd == 0:
        raise ValueError('Ganancias finitas no negativas, al menos una positiva')
    return dict(kp=kp, ki=ki, kd=kd, tf_s=base['tf_s'],
                c=modelo['friccion']['c_rpm_s'], b=modelo['friccion']['b_1_s'],
                dmax=dmax, puntos=puntos, liberado=modelo['freno']['liberado_deg'], ts=args.periodo / 1000,
                pendiente=args.rampa, max_freno=args.max_freno)


def mejoras(modelo, args, perfil):
    """Parametros de las mejoras pedidas (docs/05 §5.7); diccionario vacio si no hay ninguna."""
    resultado = {}
    if args.regiones:
        alta = der.ganancias_region_alta(modelo, perfil['dmax'], perfil['ts'])
        resultado['regiones'] = dict(kp=alta['kp'], ki=alta['ki'], umbral_rpm=der.umbral_regiones(modelo),
                                     histeresis=der.HISTERESIS_REGIONES)
    if args.perturbacion:
        maximo = modelo['freno']['angulos_deg'][-1]
        if args.max_freno + args.perturbacion > maximo:
            raise ValueError(f'--max-freno + --perturbacion supera {maximo:g}°, el maximo ensayado del modelo')
        resultado['perturbacion'] = dict(grados=args.perturbacion, inicio_ms=args.perturbacion_inicio)
    if args.antibloqueo:
        sigma_rel = der.ruido_relativo(RAIZ / 'datos' / args.nombre)
        resultado['antibloqueo'] = dict(k=der.k_antibloqueo(sigma_rel, perfil['ts']), n=der.ANTIBLOQUEO_MUESTRAS,
                                        liberacion_ms=der.t_liberacion_ms(modelo))
    return resultado


def comandos_mejoras(parametros):
    """Ordenes PIDG, PIDX y PIDA; van despues de PID, que las reinicia."""
    ordenes = []
    if 'regiones' in parametros:
        r = parametros['regiones']
        ordenes.append(f'PIDG {r["kp"]:.9g} {r["ki"]:.9g} {r["umbral_rpm"]:.9g}')
    if 'perturbacion' in parametros:
        p = parametros['perturbacion']
        ordenes.append(f'PIDX {p["grados"]:.9g} {p["inicio_ms"]:.9g}')
    if 'antibloqueo' in parametros:
        a = parametros['antibloqueo']
        ordenes.append(f'PIDA {a["k"]:.9g} {a["n"]:d} {a["liberacion_ms"]:.9g}')
    return ordenes


def angulo(u, perfil):
    """Inversa de la curva: u = 0 libera; menor que el contacto usa el primer angulo activo."""
    if u <= 0:
        return perfil['liberado']
    return float(np.interp(u, [p[1] for p in perfil['puntos']], [p[0] for p in perfil['puntos']]))


def simular(modelo, perfil, motor, parametros=None):
    """Misma ley, anti-windup y mejoras que el firmware sobre la planta completa (no solo G(s)).
    Filas de 10 columnas, como las del firmware."""
    parametros = parametros or {}
    f = modelo['freno']
    w = der.meseta(RAIZ / 'datos' / modelo['_campana'], motor)
    rpm_bajo, rpm_alto = sorted(f['rpm_niveles'])
    tau = float(np.interp(w, [rpm_bajo, rpm_alto], [f['tau_bajo_s'], f['tau_alto_s']]))
    ts = perfil['ts']
    dt = ts / 10
    regiones = parametros.get('regiones')
    perturbacion = parametros.get('perturbacion')
    antibloqueo = parametros.get('antibloqueo')
    integral = derivada = fuerza = 0.0
    previa = w * RAD
    referencia_inicial = inicio_control = detenido = None
    region = -1
    historia, liberado_hasta = [], None
    a_previo = perfil['liberado']
    filas = []
    for k in range(int(60 / ts)):
        t = k * ts
        if t >= ESPERA_FRENO_MS / 1000 and referencia_inicial is None:
            referencia_inicial, inicio_control = w, t
        ref = w if referencia_inicial is None else max(0, referencia_inicial - perfil['pendiente'] * (t - inicio_control))
        e = (w - ref) * RAD
        activo = referencia_inicial is not None and w > 0
        kp, ki = perfil['kp'], perfil['ki']
        if activo and regiones:
            umbral = regiones['umbral_rpm']
            histeresis = regiones['histeresis'] * umbral
            if region < 0:
                region = int(w >= umbral)
            elif region == 1 and w < umbral - histeresis:
                region = 0
            elif region == 0 and w >= umbral + histeresis:
                region = 1
            if region:
                kp, ki = regiones['kp'], regiones['ki']
        liberando = False
        if activo and antibloqueo:
            if liberado_hasta is not None and t < liberado_hasta:
                liberando = True
            else:
                if liberado_hasta is not None:
                    historia, liberado_hasta = [], None
                historia = (historia + [(t, w)])[-(antibloqueo['n'] + 1):]
                if len(historia) == antibloqueo['n'] + 1:
                    t0, w_0 = historia[0]
                    limite = (perfil['c'] + perfil['b'] * w + der.desaceleracion(modelo, a_previo)
                              + antibloqueo['k'] * w)
                    if (w_0 - w) / (t - t0) > limite:
                        liberando, liberado_hasta, historia = True, t + antibloqueo['liberacion_ms'] / 1000, []
        if liberando:
            u, saturado = 0.0, 0
        else:
            alfa = perfil['tf_s'] / (perfil['tf_s'] + ts)
            derivada = alfa * derivada + perfil['kd'] / (perfil['tf_s'] + ts) * (w * RAD - previa)
            base = max(0, min(1, (perfil['pendiente'] - perfil['c'] - perfil['b'] * w) / perfil['dmax']))
            solicitada = base + kp * e + integral + derivada
            u = max(0, min(1, solicitada)) if activo else 0
            if activo and not ((solicitada > 1 and e > 0) or (solicitada < 0 and e < 0)):
                integral += ki * ts * e
            saturado = int(u != solicitada)
        previa = w * RAD
        a = angulo(u, perfil)
        aplicada = 0.0
        if perturbacion and u > 0 and t - inicio_control >= perturbacion['inicio_ms'] / 1000:
            aplicada = min(180.0, a + perturbacion['grados']) - a
            a += aplicada
        filas.append([t * 1000, a, w, ref, w - ref, u, saturado, max(region, 0), aplicada, int(liberando)])
        a_previo = a
        if w == 0:
            if detenido is None:
                detenido = t
            if t - detenido >= 1:
                break
        for _ in range(10):
            objetivo = 0 if u <= 0 else der.desaceleracion(modelo, a)
            fuerza = objetivo if tau <= 0 else objetivo + (fuerza - objetivo) * math.exp(-dt / tau)
            w = max(0, w - dt * (perfil['c'] + perfil['b'] * w + fuerza))
    return filas


def dibujar(ruta, mostrar=False):
    import matplotlib
    matplotlib.use('QtAgg' if mostrar else 'Agg')
    if mostrar:
        os.environ['QT_API'] = 'pyside6'
    import matplotlib.pyplot as plt
    datos = met.cargar(ruta, rampa_rpm_s=FINAL_RAMPA)
    t = datos['t_s']
    fig, ax = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
    ax[0].plot(t, datos['velocidad_rpm'], label='RPM simuladas' if 'Sim_' in ruta.name else 'RPM medidas')
    ax[0].plot(t, datos['referencia_rpm'], '--', label='Referencia')
    ax[0].set_ylabel('RPM')
    ax[0].legend()
    ax[1].plot(t, datos['error_rpm'])
    ax[1].set_ylabel('Error RPM (real-ref)')
    ax[2].plot(t, datos['freno_deg'], label='Orden del servo')
    ax[2].set_ylabel('Grados')
    ax[2].set_xlabel('Tiempo s')
    for eje in ax:
        eje.grid(True, alpha=.3)
    fig.suptitle(ruta.stem)
    fig.tight_layout()
    if mostrar:
        plt.show()
    else:
        fig.savefig(ruta.with_suffix('.png'), dpi=140)
        plt.close(fig)


def confirmar_comando(placa, texto, timeout_s=2):
    """Espera la confirmacion propia de cada orden, sin confundir eventos con ACK."""
    partes = texto.split()
    orden = partes[0]
    esperado = 'PID_CONFIG' if orden in ORDENES_PID else orden
    placa.enviar(texto)
    limite = time.monotonic() + timeout_s
    while time.monotonic() < limite:
        tipo, m = placa.linea()
        if tipo != 'json':
            continue
        if m.get('tipo') == 'error':
            # El salto inicial puede cerrar una orden anterior truncada. Solo
            # durante resincronizacion STOP se ignora ese error de delimitacion.
            if orden == 'STOP' and texto.startswith('\n') and m.get('motivo') in ('comando_invalido', 'linea_descartada'):
                continue
            raise RuntimeError(f'{texto}: {m.get("motivo", m)}')
        if m.get('tipo') == 'listo':
            raise RuntimeError(f'{texto}: la placa se reinicio durante la configuracion')
        if orden == 'FRENO':
            if (m.get('tipo') == 'evento' and m.get('evento') == 'freno' and
                    isinstance(m.get('valor'), (int, float)) and
                    math.isclose(m['valor'], float(partes[1]), rel_tol=0, abs_tol=.001)):
                return m
        elif m.get('tipo') == 'ok' and m.get('comando') == esperado:
            return m
    confirmacion = 'evento freno con el angulo solicitado' if orden == 'FRENO' else f'ok {esperado}'
    raise RuntimeError(f'{texto}: sin confirmacion ({confirmacion})')


def sincronizar_parada(placa):
    """STOP es idempotente. Recupera una linea previa truncada y verifica STATUS.
    No se reintentan PIDP ni ENSAYOPID: no son ordenes idempotentes.
    """
    ultimo = 'sin respuesta'
    for intento in range(3):
        try:
            confirmar_comando(placa, '\nSTOP', 1.5)
            placa.enviar('STATUS')
            estado = placa.esperar('estado', 1)
            if estado and estado.get('tipo') == 'estado' and estado.get('hardware_listo') and \
                    estado.get('motor_porcentaje') == 0 and not estado.get('acelerando') and not estado.get('registrando'):
                return estado
            ultimo = f'STATUS no confirma reposo: {estado}'
        except RuntimeError as error:
            ultimo = str(error)
        print(f'  sincronizando parada ({intento + 1}/3): {ultimo}')
    raise RuntimeError('No se pudo confirmar la parada y el estado de la placa: ' + ultimo)


def leer_fila(texto, anterior=None):
    """Fila PID de 7 columnas (capturas anteriores) o 10 (con region, perturbacion y antibloqueo)."""
    partes = texto.split(',')
    if len(partes) not in (len(CAMPOS), len(CAMPOS_MEJORAS)):
        raise ValueError(f'{len(partes)} columnas, se esperaban {len(CAMPOS)} o {len(CAMPOS_MEJORAS)}')
    fila = [float(v) for v in partes]
    if not all(math.isfinite(fila[j]) for j in (0, 1, 3, 5, 6)) or fila[0] < 0:
        raise ValueError('Tiempo, angulo, referencia o accion no finitos')
    if anterior is not None and fila[0] <= anterior:
        raise ValueError('Tiempo repetido o fuera de orden')
    if not 0 <= fila[5] <= 1 or fila[6] not in (0, 1):
        raise ValueError('Accion o saturacion fuera del rango')
    if len(fila) == len(CAMPOS_MEJORAS) and (fila[7] not in (0, 1) or fila[9] not in (0, 1) or not math.isfinite(fila[8])):
        raise ValueError('Region, perturbacion o antibloqueo fuera del rango')
    # NaN en RPM/error representa falta de medida, no un error de formato.
    return fila


def configurar_placa(placa, args, perfil, parametros):
    """Valida la placa contra el modelo y envia CONFIG, freno liberado, PID, curva y mejoras."""
    config = placa.configuracion()
    if not all(g in config for g in ('ensayo', 'sensor', 'servo', 'motor')):
        raise RuntimeError('Falta CONFIG de la placa')
    if args.motor > config['motor']['maximo_porcentaje']:
        raise ValueError('Motor supera el limite de la placa')
    if perfil['puntos'][0][0] < config['servo']['minimo_deg'] or args.max_freno > config['servo']['maximo_deg']:
        raise ValueError('Curva fuera de los limites de servo de la placa')
    if perfil['liberado'] != config['servo']['liberado_deg']:
        raise ValueError('El liberado de la placa difiere del modelo')
    # JSON/modelo y CLI trabajan en RPM; PIDM y las ganancias usan rad/s.
    # Se convierte c y Dmax una sola vez al enviar; b (1/s) no cambia de unidad.
    ordenes = [f'CONFIG {args.periodo} 60000 100', f'FRENO {perfil["liberado"]:g}',
               f'PID {perfil["kp"]:.9g} {perfil["ki"]:.9g} {perfil["kd"]:.9g}',
               f'PIDM {perfil["c"] * RAD:.9g} {perfil["b"]:.9g} {perfil["dmax"] * RAD:.9g}',
               f'PIDR {args.rampa:g} {perfil["puntos"][0][0]:g} {args.max_freno:g}',
               f'PIDF {perfil["tf_s"] * 1000:.9g}']
    ordenes += [f'PIDP {a:.9g} {u:.9g}' for a, u in perfil['puntos']]
    for orden in ordenes + comandos_mejoras(parametros):
        confirmar_comando(placa, orden)
    return config


def medir(args, modelo, perfil, parametros, ruta):
    from campana_identificacion import Placa
    placa = Placa(args.puerto)
    registro = ruta.with_suffix('.serial.txt').open('x', encoding='utf-8')

    def registrar(linea):
        registro.write(linea.decode('utf-8', 'backslashreplace') + '\n')
        registro.flush()
    placa.observador = registrar
    meta = dict(modelo=modelo, perfil=perfil, parametros=vars(args), etiqueta=args.etiqueta, mejoras=parametros,
                eventos=[], configuracion={}, lineas_invalidas=[], registro_serial=ruta.with_suffix('.serial.txt').name,
                completo=False)
    filas, fin, error = [], None, None
    try:
        sincronizar_parada(placa)
        config = configurar_placa(placa, args, perfil, parametros)
        print(f'PID rad/s: Kp={perfil["kp"]:.6g}, Ki={perfil["ki"]:.6g}, Kd={perfil["kd"]:.6g}'
              + (f' · mejoras: {", ".join(parametros)}' if parametros else ''))
        print(f'Motor {args.motor:g} %, rampa {args.rampa:g} RPM/s, freno hasta {args.max_freno:g}°, Ts={args.periodo} ms')
        input('Disco detenido y montaje listo. Enter para iniciar el ensayo PID; Ctrl+C cancela: ')
        if placa.velocidad() not in (0, None):
            raise RuntimeError('El disco sigue girando')
        placa.enviar(f'ENSAYOPID {args.motor:g} {ESPERA_FRENO_MS}')
        limite = time.monotonic() + config['motor']['maximo_impulso_ms'] / 1000 + 65
        ultima, cabecera = 0, None
        with ruta.open('x', encoding='utf-8', newline='') as archivo:
            escritor = csv.writer(archivo)
            while time.monotonic() < limite:
                tipo, m = placa.linea()
                if tipo == 'json':
                    if m.get('tipo') == 'error':
                        raise RuntimeError(m.get('motivo', str(m)))
                    if m.get('tipo') == 'listo':
                        raise RuntimeError('La placa se reinicio durante el ensayo')
                    if m.get('tipo') == 'inicio':
                        meta['inicio'] = m
                    elif m.get('tipo') == 'configuracion':
                        meta['configuracion'][m['grupo']] = m
                    elif m.get('tipo') == 'evento':
                        meta['eventos'].append(m)
                    elif m.get('tipo') == 'fin':
                        fin = m
                        break
                    elif m.get('tipo') == 'estabilidad':
                        print(f'  acelerando: {m.get("velocidad_rpm")} RPM · {m.get("lecturas")}/{m.get("requeridas")}')
                elif tipo == 'fila':
                    if m in (','.join(CAMPOS), ','.join(CAMPOS_MEJORAS)):
                        cabecera = m.split(',')
                        escritor.writerow(cabecera)
                        continue
                    if not cabecera:
                        continue
                    try:
                        fila = leer_fila(m, filas[-1][0] if filas else None)
                        if len(fila) != len(cabecera):
                            raise ValueError(f'{len(fila)} columnas, la cabecera tiene {len(cabecera)}')
                    except ValueError as exc:
                        meta['lineas_invalidas'].append(dict(linea=m, motivo=str(exc), despues_de_filas=len(filas)))
                        print(f'  Linea serial invalida: {m!r} ({exc}); se conserva en el registro')
                        continue
                    escritor.writerow(m.split(','))
                    filas.append(fila)
                    if time.monotonic() - ultima >= .1:
                        print(f'  {fila[0] / 1000:5.2f} s · real {fila[2]:7.1f} · ref {fila[3]:7.1f} RPM · '
                              f'u {fila[5]:.3f} · freno {fila[1]:.1f}°')
                        ultima = time.monotonic()
            if fin is None:
                raise RuntimeError('Se agoto la espera sin FIN de la placa')
        meta['fin'] = fin
        # FIN valida la produccion en placa; el recuento y las lineas invalidas
        # verifican el transporte hasta este CSV. Tener un archivo no basta para
        # admitirlo como repeticion completa de una campana.
        meta['completo'] = (bool(filas) and bool(fin.get('completo')) and len(filas) == fin.get('enviadas')
                            and not meta['lineas_invalidas'])
        if not meta['completo']:
            raise RuntimeError(f'Captura incompleta: {fin.get("motivo", "sin motivo")}; '
                               f'{len(filas)} filas recibidas / {fin.get("enviadas", "?")} enviadas; '
                               f'{fin.get("vencimientos_perdidos", "?")} muestras perdidas; '
                               f'{len(meta["lineas_invalidas"])} lineas invalidas')
    except (Exception, KeyboardInterrupt) as exc:
        error = str(exc) or 'Cancelado por el operador'
        meta['error'] = error
    finally:
        # Conserva metadatos y serial aun al cancelar o fallar; se intenta STOP
        # antes de cerrar el puerto y el intento incompleto no cuenta en cobertura.
        try:
            sincronizar_parada(placa)
        except (OSError, RuntimeError) as stop_error:
            meta['error_STOP'] = str(stop_error)
        finally:
            placa.serie.close()
            registro.close()
        meta['muestras_recibidas'] = len(filas)
        ruta.with_suffix('.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    if error:
        print('Ensayo interrumpido:', error)
    return filas, 0 if meta['completo'] else 1


def resumir(ruta, parametros, campana, rampa=None):
    """Metricas de docs/05 §5.6 (y de la mejora activa); se imprimen y se guardan en el JSON."""
    try:
        sigma_rel = der.ruido_relativo(campana)
        datos = met.cargar(ruta, rampa_rpm_s=rampa)
        resultado = met.metricas(datos, sigma_rel)
        if 'perturbacion' in parametros:
            resultado.update(met.recuperacion(datos, parametros['perturbacion']['inicio_ms'], sigma_rel))
        if 'antibloqueo' in parametros:
            resultado.update(met.antibloqueo(datos, parametros['antibloqueo']['n']))
    except (ValueError, KeyError) as error:
        print(f'  (sin metricas: {error})')
        return None
    ruta_json = ruta.with_suffix('.json')
    meta = json.loads(ruta_json.read_text(encoding='utf-8'))
    meta['metricas'] = resultado
    ruta_json.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'  IAE {resultado["iae"]:.0f} RPM·s · RMSE {resultado["rmse"]:.1f} · sesgo {resultado["sesgo"]:.0f} RPM · '
          f'cruces {resultado["cruces"]} · frenado {resultado["tiempo_frenado"]:.2f} s'
          + (f' · saturacion {resultado["saturacion"]:.1f} %' if 'saturacion' in resultado else ''))
    if 'tiempo_recuperacion' in resultado:
        recuperacion = (f'recuperacion {resultado["tiempo_recuperacion"]:.2f} s' if resultado['salio_de_banda']
                        else 'el error no salio de la banda de ruido')
        print(f'  perturbacion: error maximo {resultado["error_max_perturbacion"]:.0f} RPM · {recuperacion} '
              '(nan = no volvio a la banda)')
    if 'activaciones' in resultado:
        print(f'  antibloqueo: {resultado["activaciones"]} activaciones · desaceleracion maxima '
              f'{resultado["desaceleracion_max"]:.0f} RPM/s · ultima lectura {resultado["ultima_lectura"]:.0f} RPM')
    return resultado


def nombre_captura(tipo, args, *partes):
    etiqueta = f'_{args.etiqueta}' if args.etiqueta else ''
    detalle = ''.join(f'_{p}' for p in partes)
    return f'{tipo}{etiqueta}_m{args.motor:g}{detalle}_{datetime.now():%Y%m%d_%H%M%S_%f}_{uuid.uuid4().hex[:8]}'


def nombre_lote(texto):
    if not re.fullmatch(r'[A-Za-z0-9_-]+', texto):
        raise argparse.ArgumentTypeError('El lote solo admite letras, numeros, _ y -')
    return texto


def raiz_control(args):
    return RAIZ / 'datos' / args.nombre / 'control'


def directorio_lote(args):
    root = raiz_control(args)
    lote = getattr(args, 'lote', None)
    return root / 'lotes' / nombre_lote(lote) if lote else root


def archivos_control(args, patron='PID_*.json'):
    """Sin lote: solo historicos y capturas planas antiguas. Con lote: solo ese lote.

    Las intervenciones manuales se conservan, pero no son repeticiones de condiciones normales.
    """
    root = raiz_control(args)
    if getattr(args, 'lote', None):
        rutas = directorio_lote(args).rglob(patron)
    else:
        rutas = [*root.glob(patron), *(root / 'historico').rglob(patron)]
    return sorted(p for p in rutas if 'intervencion_manual' not in p.relative_to(root).parts)


def directorio_salida(args, tipo):
    root = directorio_lote(args)
    if not getattr(args, 'lote', None):
        return root  # compatibilidad con comandos anteriores
    if args.simular:
        grupo, variante = 'simulaciones', args.etiqueta or 'normal'
    elif getattr(args, 'muestreo', False):
        grupo, variante = 'periodos', args.caso_muestreo
    elif args.final:
        grupo, variante = 'comparacion', f'{tipo}_m{args.motor:g}'
    elif args.estudio:
        grupo, variante = 'sintonia', args.caso_estudio
    elif args.pendientes:
        grupo = 'sensibilidad'
        variante = next(c for c, motor, rampa, ts in CASOS
                        if (motor, rampa, ts) == (args.motor, args.rampa, args.periodo))
    elif args.regiones or args.perturbacion or args.antibloqueo:
        grupo, variante = 'mejoras', args.etiqueta or 'combinadas'
    else:
        grupo, variante = 'individuales', args.etiqueta or tipo
    return root / grupo / nombre_lote(variante)


def lazo_abierto(args, modelo):
    """ENSAYO con angulo fijo (docs/05 §5.5); sin angulo usa D(theta) = alpha - c - b*w0/2."""
    import consola
    from campana_identificacion import Placa, correr, esperar_detenido, guardar_grafica
    campana = RAIZ / 'datos' / args.nombre
    if not 0 < args.motor <= MOTOR_MAXIMO:
        raise ValueError(f'Motor mayor que 0 y hasta {MOTOR_MAXIMO:g} %')
    w0 = der.meseta(campana, args.motor)
    theta = args.lazo_abierto if args.lazo_abierto else round(der.angulo_lazo_abierto(modelo, w0, args.rampa), 1)
    angulos = modelo['freno']['angulos_deg']
    if not angulos[0] <= theta <= angulos[-1]:
        raise ValueError(f'Angulo fuera de la curva identificada ({angulos[0]:g}-{angulos[-1]:g}°)')
    placa = Placa(args.puerto)
    try:
        sincronizar_parada(placa)
        config = placa.configuracion()
        print(f'Lazo abierto: motor {args.motor:g} %, freno fijo {theta:g}° (meseta {w0:.0f} RPM, rampa {args.rampa:g} RPM/s)')
        input('Disco detenido y montaje listo. Enter para iniciar; Ctrl+C cancela: ')
        esperar_detenido(placa)
        consola.DATOS = directorio_salida(args, 'LA')
        consola.DATOS.mkdir(parents=True, exist_ok=True)
        ensayo = dict(motor=args.motor, freno=theta, espera_ms=ESPERA_FRENO_MS, duracion_s=60,
                      nombre=nombre_captura('LA', args, f'f{theta:g}'))
        captura, rpm_inicial, motivo = correr(placa, ensayo, config['motor']['maximo_impulso_ms'] / 1000)
    finally:
        placa.serie.close()
    print(f'\n  cierre: {motivo}')
    if not captura or not captura.filas:
        return 1
    ruta = captura.ruta('.csv')
    meta = json.loads(ruta.with_suffix('.json').read_text(encoding='utf-8'))
    meta.update(lazo_abierto=True, etiqueta=args.etiqueta, rampa=args.rampa, motor=args.motor, angulo_deg=theta,
                angulo_regla='D(theta) = alpha - c - b*w0/2' if not args.lazo_abierto else 'manual',
                meseta_rpm=w0, modelo_fecha=modelo.get('fecha'))
    ruta.with_suffix('.json').write_text(json.dumps(meta, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    guardar_grafica(ruta)
    if meta.get('completo'):
        resumir(ruta, {}, campana, rampa=args.rampa)
    return 0 if meta.get('completo') else 1


def cobertura(args, modelo, configuraciones=None):
    """Capturas PID completas que cuentan para cada configuracion (mismo modelo, parametros y perfil,
    filas integras y sin mejoras activas)."""
    if configuraciones is None:
        configuraciones = {}
        for caso, motor, rampa, periodo in CASOS:
            configuracion = argparse.Namespace(**vars(args))
            configuracion.motor, configuracion.rampa, configuracion.periodo = motor, rampa, periodo
            configuraciones[caso] = configuracion
    resultados = {caso: [] for caso in configuraciones}
    carpeta = raiz_control(args)
    for ruta in archivos_control(args):
        # No se acredita una repeticion por su nombre: se contrasta el perfil
        # completo, modelo, mejoras y filas para no mezclar sintonias o simulaciones.
        try:
            meta = json.loads(ruta.read_text(encoding='utf-8'))
            if not meta.get('completo') or meta.get('modelo') != modelo or meta.get('mejoras'):
                continue
            a, guardado = meta['parametros'], meta['perfil']
            for caso, configuracion in configuraciones.items():
                if a.get('caso_muestreo') != getattr(configuracion, 'caso_muestreo', None):
                    continue
                if (a['motor'], a['rampa'], a['periodo']) != (configuracion.motor, configuracion.rampa, configuracion.periodo):
                    continue
                esperado = preparar(modelo, configuracion)
                if not all(math.isclose(guardado[k], esperado[k], rel_tol=1e-9, abs_tol=1e-12)
                           for k in esperado if k != 'puntos'):
                    continue
                if np.shape(guardado['puntos']) != np.shape(esperado['puntos']) or \
                        not np.allclose(guardado['puntos'], esperado['puntos'], rtol=1e-9, atol=1e-12):
                    continue
                with ruta.with_suffix('.csv').open(encoding='utf-8') as archivo:
                    filas = list(csv.DictReader(archivo))
                if len(filas) != meta['fin']['enviadas'] or not filas:
                    continue
                anterior = None
                for fila in filas:
                    anterior = leer_fila(','.join(fila[k] for k in CAMPOS), anterior)[0]
                resultados[caso].append(ruta.relative_to(carpeta).as_posix())
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return resultados


def cobertura_lazo_abierto(args, modelo, motor):
    """Capturas LA completas con el motor, la rampa final y el angulo de la regla."""
    w0 = der.meseta(RAIZ / 'datos' / args.nombre, motor)
    theta = round(der.angulo_lazo_abierto(modelo, w0, FINAL_RAMPA), 1)
    hechas = []
    for ruta in archivos_control(args, 'LA_*.json'):
        try:
            meta = json.loads(ruta.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if meta.get('completo') and meta.get('lazo_abierto') and meta.get('motor') == motor and \
                meta.get('rampa') == FINAL_RAMPA and math.isclose(meta.get('angulo_deg', -1), theta, abs_tol=1e-6):
            hechas.append(ruta.relative_to(raiz_control(args)).as_posix())
    return hechas


def configuraciones_estudio(args, modelo):
    """Variantes del estudio de Ki y Kd con Kp fijo (docs/05 §5.5)."""
    configuraciones = {}
    for caso, kp, ki, kd in der.variantes_estudio(modelo):
        actual = argparse.Namespace(**vars(args))
        for clave, valor in der.ESTUDIO_ENSAYO.items():
            setattr(actual, clave, valor)
        actual.kp, actual.ki, actual.kd, actual.caso_estudio = kp, ki, kd, caso
        configuraciones[caso] = actual
    return configuraciones


def campana_estudio(args, modelo):
    repeticiones = args.repeticiones
    configuraciones = configuraciones_estudio(args, modelo)
    hechos = cobertura(args, modelo, configuraciones)
    for caso, actual in configuraciones.items():
        print(f'{caso}: Kp={actual.kp:g}, Ki={actual.ki:g}, Kd={actual.kd:g}: '
              f'{len(hechos[caso])}/{repeticiones} completos; faltan {max(0, repeticiones - len(hechos[caso]))}')
    if args.listar:
        return 0
    if not args.puerto:
        raise ValueError('--estudio requiere puerto para los ensayos reales')
    # Una captura por variante y pasada; alternar el orden reduce el efecto de la deriva.
    for ronda in range(repeticiones):
        casos = list(configuraciones)
        if ronda % 2:
            casos.reverse()
        for caso in casos:
            if len(hechos[caso]) > ronda:
                continue
            print(f'\nEstudio {caso}: captura {len(hechos[caso]) + 1}/{repeticiones}; motor 35 %, rampa 600, Ts 20 ms')
            codigo = ejecutar(configuraciones[caso], modelo)
            if codigo:
                print('Estudio interrumpido; reanudar con el mismo comando --estudio.')
                return codigo
            hechos[caso].append('completada_en_esta_ejecucion')
    print('Estudio completo. Comparar resultados antes de elegir Ki o Kd finales.')
    return 0


def campana(args, modelo):
    hechos = cobertura(args, modelo)
    for caso, motor, rampa, periodo in CASOS:
        print(f'{caso}: motor {motor} %, rampa {rampa} RPM/s, periodo {periodo} ms: '
              f'{len(hechos[caso])}/2 completos; faltan {max(0, 2 - len(hechos[caso]))}')
    if args.listar:
        return 0
    if not args.puerto:
        raise ValueError('--pendientes requiere puerto para los ensayos reales')
    # Primero recuperar F; no se cambia ninguna ganancia entre casos.
    for caso, motor, rampa, periodo in sorted(CASOS, key=lambda c: c[0] != 'F'):
        faltan = max(0, 2 - len(hechos[caso]))
        for n in range(faltan):
            print(f'\nCaso {caso}, repeticion pendiente {n + 1}/{faltan}')
            actual = argparse.Namespace(**vars(args))
            actual.motor, actual.rampa, actual.periodo = motor, rampa, periodo
            codigo = ejecutar(actual, modelo)
            if codigo:
                print('Campana interrumpida; las capturas completas se conservan. Reanudar con --pendientes.')
                return codigo
    print('Campana completa: dos capturas validas por caso.')
    return 0


def ganancias_finales(args):
    """Ganancias de la comparacion final: --kp/--ki/--kd o control/sintonia.json (docs/05 §5.5)."""
    if any(getattr(args, g) is not None for g in ('kp', 'ki', 'kd')):
        return dict(kp=args.kp, ki=args.ki, kd=args.kd)
    ruta = directorio_lote(args) / 'sintonia.json'
    if not ruta.exists():
        raise ValueError(f'Faltan las ganancias finales: crear {ruta.relative_to(RAIZ)} con kp, ki y kd '
                         'o indicar --kp --ki --kd')
    elegidas = json.loads(ruta.read_text(encoding='utf-8'))['ganancias_finales']
    return dict(kp=elegidas['kp'], ki=elegidas['ki'], kd=elegidas['kd'])


def preparar_muestreo(args, modelo, guardar=False):
    """Congela el modelo y las ganancias de origen sin editar la sintonía elegida."""
    ruta = directorio_lote(args) / 'plan_muestreo.json'
    if not args.lote:
        raise ValueError('--muestreo requiere --lote para separar las capturas')
    if any(getattr(args, g) is not None for g in ('kp', 'ki', 'kd')):
        raise ValueError('--muestreo usa ganancias finales guardadas; no combinar con --kp/--ki/--kd')
    if ruta.exists():
        plan = json.loads(ruta.read_text(encoding='utf-8'))
        if plan['modelo'] != modelo or plan['repeticiones'] != args.repeticiones:
            raise ValueError('El modelo o las repeticiones difieren del plan de muestreo; usar otro lote')
        if args.ganancias_de and args.ganancias_de != plan['ganancias_de']:
            raise ValueError('El origen de ganancias difiere del plan de muestreo')
        return plan
    origen = argparse.Namespace(**vars(args))
    origen.lote = args.ganancias_de or args.lote
    fuente = directorio_lote(origen) / 'sintonia.json'
    ganancias = ganancias_finales(origen)
    plan = dict(version=1, tipo='muestreo', ganancias_de=origen.lote, ganancias_finales=ganancias,
                sha256_sintonia=hashlib.sha256(fuente.read_bytes()).hexdigest(), modelo=modelo,
                repeticiones=args.repeticiones, motor=35, rampa=600, max_freno=155, periodos_ms=[20, 40])
    if guardar:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with ruta.open('x', encoding='utf-8') as archivo:
            json.dump(plan, archivo, indent=2, ensure_ascii=False)
            archivo.write('\n')
    return plan


def configuraciones_muestreo(args, modelo):
    plan = preparar_muestreo(args, modelo)
    configuraciones = {}
    for ts in plan['periodos_ms']:
        actual = argparse.Namespace(**vars(args))
        actual.motor, actual.rampa, actual.max_freno = plan['motor'], plan['rampa'], plan['max_freno']
        actual.periodo, actual.muestreo, actual.caso_muestreo = ts, True, f'TS{ts}'
        actual.kp, actual.ki, actual.kd = (plan['ganancias_finales'][g] for g in ('kp', 'ki', 'kd'))
        preparar(modelo, actual)  # validar ambos perfiles antes de mover el banco
        configuraciones[actual.caso_muestreo] = actual
    return configuraciones


def campana_muestreo(args, modelo):
    configuraciones = configuraciones_muestreo(args, modelo)
    hechos = cobertura(args, modelo, configuraciones)
    perfil = preparar(modelo, configuraciones['TS20'])
    print(f'Muestreo: motor 35 %, rampa 600 RPM/s, maximo 155°, '
          f'Kp={perfil["kp"]:g}, Ki={perfil["ki"]:g}, Kd={perfil["kd"]:g}')
    for caso in configuraciones:
        print(f'{caso}: {len(hechos[caso])}/{args.repeticiones} completos; '
              f'faltan {max(0, args.repeticiones - len(hechos[caso]))}')
    if args.listar:
        return 0
    if not args.puerto:
        raise ValueError('--muestreo requiere puerto para los ensayos reales')
    preparar_muestreo(args, modelo, guardar=True)
    for ronda in range(args.repeticiones):
        for caso in list(configuraciones)[::(-1 if ronda % 2 else 1)]:
            if len(hechos[caso]) > ronda:
                continue
            print(f'\nMuestreo {caso}: repeticion {len(hechos[caso]) + 1}/{args.repeticiones}')
            codigo = ejecutar(configuraciones[caso], modelo)
            if codigo:
                print('Muestreo interrumpido; reanudar con el mismo comando.')
                return codigo
            hechos[caso].append('completada_en_esta_ejecucion')
    print('Muestreo completo. Comparar seguimiento, variabilidad y tiempos reales del registro.')
    return 0


def campana_final(args, modelo):
    """Lazo abierto y PID a 35 % y 25 %, rampa 600, tres repeticiones; alterna condiciones."""
    ganancias = ganancias_finales(args)
    configuraciones = {}
    for motor in FINAL_MOTORES:
        actual = argparse.Namespace(**vars(args))
        actual.motor, actual.rampa, actual.periodo = motor, FINAL_RAMPA, 20
        actual.kp, actual.ki, actual.kd = ganancias['kp'], ganancias['ki'], ganancias['kd']
        configuraciones[f'PID_m{motor}'] = actual
    hechos = cobertura(args, modelo, configuraciones)
    for motor in FINAL_MOTORES:
        hechos[f'LA_m{motor}'] = cobertura_lazo_abierto(args, modelo, motor)
    orden = [c for motor in FINAL_MOTORES for c in (f'PID_m{motor}', f'LA_m{motor}')]
    print(f'Ganancias finales: Kp={ganancias["kp"]:g}, Ki={ganancias["ki"]:g}, Kd={ganancias["kd"]:g}')
    for caso in orden:
        print(f'{caso}: {len(hechos[caso])}/{FINAL_REPETICIONES} completos')
    if args.listar:
        return 0
    if not args.puerto:
        raise ValueError('--final requiere puerto para los ensayos reales')
    for ronda in range(FINAL_REPETICIONES):
        for caso in orden:
            if len(hechos[caso]) > ronda:
                continue
            tipo, motor = caso.split('_m')
            actual = argparse.Namespace(**vars(configuraciones.get(caso, args)))
            actual.motor, actual.rampa = int(motor), FINAL_RAMPA
            print(f'\nFinal {caso}: repeticion {len(hechos[caso]) + 1}/{FINAL_REPETICIONES}')
            if tipo == 'LA':
                actual.lazo_abierto = 0.0
                codigo = lazo_abierto(actual, modelo)
            else:
                codigo = ejecutar(actual, modelo)
            if codigo:
                print('Campana final interrumpida; reanudar con --final.')
                return codigo
            hechos[caso].append('completada_en_esta_ejecucion')
    print('Comparacion final completa: tres repeticiones por condicion.')
    return 0


def ejecutar(args, modelo):
    perfil = preparar(modelo, args)
    parametros = mejoras(modelo, args, perfil)
    campana_actual = RAIZ / 'datos' / args.nombre
    salida = directorio_salida(args, 'Sim' if args.simular else 'PID')
    salida.mkdir(parents=True, exist_ok=True)
    ruta = salida / (nombre_captura('Sim' if args.simular else 'PID', args) + '.csv')
    if args.simular:
        modelo['_campana'] = args.nombre
        filas, codigo = simular(modelo, perfil, args.motor, parametros), 0
        with ruta.open('x', encoding='utf-8', newline='') as archivo:
            escritor = csv.writer(archivo)
            escritor.writerow(CAMPOS_MEJORAS)
            escritor.writerows(filas)
        ruta.with_suffix('.json').write_text(json.dumps(
            dict(simulacion=True, etiqueta=args.etiqueta, perfil=perfil, mejoras=parametros, modelo=modelo),
            indent=2) + '\n', encoding='utf-8')
    else:
        if not args.puerto:
            raise ValueError('El ensayo real requiere --puerto')
        filas, codigo = medir(args, modelo, perfil, parametros, ruta)
    if filas:
        print(f'{len(filas)} filas · {ruta}')
        if args.simular or codigo == 0:
            resumir(ruta, parametros, campana_actual)
        dibujar(ruta)
        if not args.sin_abrir_grafica:
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--ver', str(ruta)])
    return codigo


def argumentos():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--nombre', default='identificacion_acrilico_20_40')
    p.add_argument('--puerto')
    p.add_argument('--simular', action='store_true')
    p.add_argument('--pendientes', action='store_true', help='repite solo los casos pendientes de A a F')
    p.add_argument('--listar', action='store_true', help='muestra cobertura sin abrir el puerto')
    p.add_argument('--estudio', action='store_true', help='compara Ki y Kd con Kp fijo y conserva los casos completos')
    p.add_argument('--muestreo', action='store_true', help='compara 20/40 ms con ganancias finales, en pasadas alternadas')
    p.add_argument('--ganancias-de', type=nombre_lote, help='muestreo: lote con sintonia.json de origen')
    p.add_argument('--final', action='store_true', help='comparacion final: lazo abierto y PID, 35 y 25 %%, 3 repeticiones')
    p.add_argument('--etiqueta', help='se agrega al nombre de la captura (letras, numeros, _ y -)')
    p.add_argument('--lote', type=nombre_lote, help='separa lectura y escritura en control/lotes/<lote>/')
    p.add_argument('--repeticiones', type=int, default=3, help='capturas por variante de --estudio o --muestreo (3)')
    p.add_argument('--lazo-abierto', type=float, nargs='?', const=0.0, default=None, metavar='GRADOS',
                   help='ENSAYO con freno fijo; sin valor usa D(theta) = rampa - c - b*w0/2')
    p.add_argument('--regiones', action='store_true', help='ganancias por region de velocidad (PIDG)')
    p.add_argument('--perturbacion', type=float, default=0.0, metavar='GRADOS',
                   help='suma estos grados al freno del PID desde --perturbacion-inicio (PIDX)')
    p.add_argument('--perturbacion-inicio', type=float, default=der.PERTURBACION_INICIO_MS, metavar='MS')
    p.add_argument('--antibloqueo', action='store_true', help='antibloqueo simplificado (PIDA)')
    p.add_argument('--motor', type=float, default=35)
    p.add_argument('--rampa', type=float, default=600)
    p.add_argument('--periodo', type=int, default=20)
    p.add_argument('--max-freno', type=float, default=155)
    for ganancia in ('kp', 'ki', 'kd'):
        p.add_argument('--' + ganancia, type=float)
    p.add_argument('--sin-abrir-grafica', action='store_true')
    p.add_argument('--ver', type=Path)
    return p


def main(lista=None):
    p = argumentos()
    args = p.parse_args(lista)
    if args.repeticiones < 1:
        p.error('--repeticiones debe ser al menos 1')
    if args.ver:
        dibujar(args.ver, True)
        return 0
    if args.etiqueta and not re.fullmatch(r'[A-Za-z0-9_-]+', args.etiqueta):
        p.error('--etiqueta solo admite letras, numeros, _ y -')
    hay_mejoras = args.regiones or args.perturbacion or args.antibloqueo
    campanas = [n for n in ('pendientes', 'estudio', 'final', 'muestreo') if getattr(args, n)]
    if len(campanas) > 1 or (campanas and (hay_mejoras or args.simular or args.lazo_abierto is not None)):
        p.error('--pendientes, --estudio, --final y --muestreo van solos (sin simulacion, mejoras o lazo abierto)')
    if args.ganancias_de and not args.muestreo:
        p.error('--ganancias-de requiere --muestreo')
    if args.lazo_abierto is not None and (hay_mejoras or args.simular):
        p.error('--lazo-abierto no se combina con mejoras ni con --simular')
    if args.listar and not campanas:
        campanas = ['pendientes']
    modelo = json.loads((RAIZ / 'datos' / args.nombre / 'modelo/modelo.json').read_text(encoding='utf-8'))
    try:
        if 'muestreo' in campanas:
            return campana_muestreo(args, modelo)
        if 'estudio' in campanas:
            if any(getattr(args, g) is not None for g in ('kp', 'ki', 'kd')):
                p.error('--estudio fija sus propias ganancias')
            return campana_estudio(args, modelo)
        if 'final' in campanas:
            return campana_final(args, modelo)
        if 'pendientes' in campanas:
            return campana(args, modelo)
        if args.lazo_abierto is not None:
            if not args.puerto:
                raise ValueError('El lazo abierto requiere --puerto')
            return lazo_abierto(args, modelo)
        return ejecutar(args, modelo)
    except ValueError as error:
        p.error(str(error))


if __name__ == '__main__':
    raise SystemExit(main())
