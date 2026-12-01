"""Parametros que se derivan del modelo identificado (modelo.json) y de la campana.

Unica fuente de las reglas de docs/06_control_pid.md: ganancias de diseno, curva inversa del freno,
variantes del estudio de sintonia, angulo del lazo abierto, regiones, perturbacion y antibloqueo.
La usan control_pid.py (ensayos y simulacion) y articulo/generar.py (valores del articulo).
"""
import csv
import json
import math
from pathlib import Path

import numpy as np

RAD = 2 * math.pi / 60  # RPM a rad/s
# Velocidad nominal sin carga del MG90S (hoja de datos): 0,1 s cada 60 grados.
SERVO_S_POR_GRADO = 0.1 / 60
# Mejoras (docs/06 §6.7).
HISTERESIS_REGIONES = 0.05        # fraccion del umbral
PERTURBACION_DEG = 2.0           # con 5 grados el freno minimo (contacto + 5) ya frena mas que la rampa
PERTURBACION_INICIO_MS = 1000.0
ANTIBLOQUEO_MUESTRAS = 5          # ventana de la desaceleracion estimada, = timeout del sensor a 20 ms
# Estudio de sintonia (docs/06 §6.5): Kp de trabajo y multiplos de Ki0; Kd absolutos en u por rad/s.
ESTUDIO_FACTOR_KP = 1.5
ESTUDIO = [('BASE', 1, 0), ('I0', 0, 0), ('I4', 4, 0), ('D1', 1, 0.0001), ('D3', 1, 0.0003)]
ESTUDIO_ENSAYO = dict(motor=35, rampa=600, periodo=20, max_freno=155)


def cifras(x, n=6):
    """Redondea a n cifras significativas. Las ganancias del estudio se configuraron asi en la placa."""
    return float(f'{x:.{n}g}')


def tau_diseno(modelo, ts_s):
    """Tiempo efectivo mas lento identificado, nunca menor que el periodo."""
    f = modelo['freno']
    return max(f['tau_alto_s'], f['tau_bajo_s'], ts_s)


def curva_freno(modelo, max_freno):
    """Desaceleracion maxima (RPM/s) hasta max_freno y puntos (angulo, fraccion) de la inversa.

    Solo admite fuerzas crecientes: una meseta conserva su extremo final. Lanza ValueError si el
    angulo maximo esta fuera de la curva o no quedan al menos dos fuerzas distintas.
    """
    f = modelo['freno']
    ang = np.asarray(f['angulos_deg'], dtype=float)
    fuerza = np.asarray(f['desaceleraciones_rpm_s'], dtype=float)
    if not ang[0] < max_freno <= ang[-1]:
        raise ValueError(f'--max-freno debe estar entre {ang[0]:g} (exclusivo) y {ang[-1]:g}')
    dmax = float(np.interp(max_freno, ang, fuerza))
    puntos = [(float(a), float(d / dmax)) for a, d in zip(ang, fuerza) if a < max_freno and d > 0]
    puntos.append((max_freno, 1.0))
    unicos = []
    for a, u in puntos:
        if unicos and u <= unicos[-1][1] + 1e-9:
            unicos[-1] = (a, u)
        else:
            unicos.append((a, u))
    if len(unicos) < 2 or len(unicos) > 16 or dmax <= 0:
        raise ValueError('La curva no permite configurar al menos dos fuerzas distintas')
    return dmax, unicos


def desaceleracion(modelo, angulo):
    """D(theta) en RPM/s por interpolacion de la curva identificada (0 fuera del contacto)."""
    f = modelo['freno']
    if angulo < f['angulos_deg'][0]:
        return 0.0
    return float(np.interp(angulo, f['angulos_deg'], f['desaceleraciones_rpm_s']))


def ganancias_base(modelo, dmax_rpm_s, ts_s):
    """Regla de diseno: Kp*Dmax = 1/(4 tau_d) (zeta = 1 en tau_d), Ki = Kp*b, Kd = 0, Tf = max(Ts, tau_d/2)."""
    tau = tau_diseno(modelo, ts_s)
    kp = 1 / (4 * tau) / (dmax_rpm_s * RAD)
    return dict(kp=kp, ki=kp * modelo['friccion']['b_1_s'], kd=0.0, tf_s=max(ts_s, tau / 2))


def ganancias_region_alta(modelo, dmax_rpm_s, ts_s):
    """Misma regla con el borde superior de la banda de tau_alto (no resuelto con los datos)."""
    tau = max(modelo['identificacion']['tau']['alto']['banda_sensibilidad_5pct_s'][1], ts_s)
    kp = 1 / (4 * tau) / (dmax_rpm_s * RAD)
    return dict(kp=kp, ki=kp * modelo['friccion']['b_1_s'], tau_s=tau)


def umbral_regiones(modelo):
    """Punto medio entre las medianas de los dos niveles identificados (RPM)."""
    return float(np.mean(modelo['freno']['rpm_niveles']))


def variantes_estudio(modelo):
    """(nombre, kp, ki, kd) del estudio: Kp = 1,5*Kp0 y Ki multiplo de Ki0, a 6 cifras como en la placa."""
    a = ESTUDIO_ENSAYO
    dmax, _ = curva_freno(modelo, a['max_freno'])
    base = ganancias_base(modelo, dmax, a['periodo'] / 1000)
    kp = cifras(ESTUDIO_FACTOR_KP * base['kp'])
    ki0 = cifras(base['ki'])
    return [(nombre, kp, cifras(factor * ki0), kd) for nombre, factor, kd in ESTUDIO]


def angulo_lazo_abierto(modelo, w0_rpm, rampa_rpm_s):
    """Angulo cuya D iguala la desaceleracion que la rampa pide a la zapata a la velocidad media:
    D(theta) = alpha - c - b*w0/2. Inversa por interpolacion de la curva."""
    f, fr = modelo['freno'], modelo['friccion']
    pedida = rampa_rpm_s - fr['c_rpm_s'] - fr['b_1_s'] * w0_rpm / 2
    d = f['desaceleraciones_rpm_s']
    if not d[0] <= pedida <= d[-1]:
        raise ValueError(f'La rampa pide {pedida:.0f} RPM/s a la zapata, fuera de la curva {d[0]:.0f}-{d[-1]:.0f}')
    return float(np.interp(pedida, d, f['angulos_deg']))


def meseta(campana, motor):
    """Velocidad de meseta (RPM) del motor dado, interpolada entre las del barrido (niveles.json)."""
    niveles = json.loads((Path(campana) / 'niveles.json').read_text(encoding='utf-8'))
    pares = sorted((float(k), float(v)) for k, v in niveles.get('mesetas_rpm', {}).items() if math.isfinite(float(v)))
    return float(np.interp(motor, [p[0] for p in pares], [p[1] for p in pares]))


def ruido(campana):
    """Dispersion de la medicion: desviacion del residuo de una recta en el tramo previo al freno de
    los ensayos escalones y freno_maximo completos, en RPM y relativa a la velocidad de ese tramo."""
    campana = Path(campana)
    residuos, relativos = [], []
    with (campana / 'indice.csv').open(newline='', encoding='utf-8') as archivo:
        indice = list(csv.DictReader(archivo))
    for fila in indice:
        if fila['grupo'] not in ('escalones', 'freno_maximo') or fila['completo'] != 'si':
            continue
        x = np.genfromtxt(campana / fila['archivo'], delimiter=',', names=True)
        t, th, w = x['tiempo_ms'], x['freno_deg'], x['velocidad_rpm']
        k = int(np.flatnonzero(th != th[0])[0])
        if k >= 5:
            r = w[:k] - np.polyval(np.polyfit(t[:k], w[:k], 1), t[:k])
            residuos.extend(r)
            relativos.extend(r / np.mean(w[:k]))
    return dict(absoluto=float(np.std(residuos, ddof=1)), relativo=float(np.std(relativos, ddof=1)))


def ruido_relativo(campana):
    """sigma_rel de ruido(): el ruido medido escala con la velocidad."""
    return ruido(campana)['relativo']


def k_antibloqueo(sigma_rel, ts_s, n=ANTIBLOQUEO_MUESTRAS):
    """Margen del umbral (1/s): tres desviaciones del ruido de la desaceleracion estimada con n muestras."""
    return 3 * math.sqrt(2) * sigma_rel / (n * ts_s)


def t_liberacion_ms(modelo):
    """Dos veces el viaje del servo entre liberado y contacto: salir del contacto y volver."""
    f = modelo['freno']
    return 2 * (f['contacto_observado_deg'] - f['liberado_deg']) * SERVO_S_POR_GRADO * 1000
