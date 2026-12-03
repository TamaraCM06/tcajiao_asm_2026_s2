"""Metricas de seguimiento de un frenado (docs/05_control.md §5.6 y §5.7).

Lee capturas PID (7 o 10 columnas) y de lazo abierto (3 columnas, la referencia se calcula con la
rampa indicada). Todas las metricas se evaluan en el mismo tramo: desde el inicio del frenado hasta
la primera lectura nula o el fin de la rampa. Error e = omega - omega_ref en RPM.
"""
import math

import numpy as np

COLUMNAS_PID = ['tiempo_ms', 'freno_deg', 'velocidad_rpm', 'referencia_rpm', 'error_rpm', 'control_norm', 'saturado']
COLUMNAS_MEJORAS = ['region', 'perturbacion_deg', 'antibloqueo']


def cargar(ruta, rampa_rpm_s=None):
    """Columnas de la captura como arreglos. Con 3 columnas (lazo abierto) exige rampa_rpm_s y
    calcula referencia y error desde la velocidad medida al primer cambio de angulo."""
    x = np.atleast_1d(np.genfromtxt(ruta, delimiter=',', names=True))
    datos = {nombre: np.asarray(x[nombre], dtype=float) for nombre in x.dtype.names}
    datos['t_s'] = datos['tiempo_ms'] / 1000
    if 'referencia_rpm' in datos:
        datos['lazo_abierto'] = False
        return datos
    if rampa_rpm_s is None:
        raise ValueError('Una captura de lazo abierto necesita la rampa para calcular la referencia')
    i0 = inicio_lazo_abierto(datos)
    t, w = datos['t_s'], datos['velocidad_rpm']
    referencia = np.where(np.arange(len(t)) < i0, w, np.maximum(0, w[i0] - rampa_rpm_s * (t - t[i0])))
    datos.update(referencia_rpm=referencia, error_rpm=w - referencia, lazo_abierto=True)
    return datos


def inicio_lazo_abierto(datos):
    cambios = np.flatnonzero(datos['freno_deg'] != datos['freno_deg'][0])
    if not len(cambios):
        raise ValueError('La captura no tiene cambio de angulo')
    return int(cambios[0])


def tramo(datos):
    """(i0, i1): inicio del frenado (u > 0 en PID, primer cambio de angulo en lazo abierto) y fin
    exclusivo (primera lectura nula o referencia nula posterior al inicio)."""
    if datos['lazo_abierto']:
        i0 = inicio_lazo_abierto(datos)
    else:
        activos = np.flatnonzero(datos['control_norm'] > 0)
        if not len(activos):
            raise ValueError('El controlador nunca actuo')
        i0 = int(activos[0])
    indices = np.arange(len(datos['t_s']))
    nulos = np.flatnonzero((datos['velocidad_rpm'] <= 0) & (indices > i0))
    fin_rampa = np.flatnonzero((datos['referencia_rpm'] <= 0) & (indices > i0))
    n = len(indices)
    return i0, min(nulos[0] if len(nulos) else n, fin_rampa[0] if len(fin_rampa) else n)


def metricas(datos, sigma_rel):
    """IAE (RPM*s), RMSE, sesgo y error maximo (RPM), tiempo de frenado (s), cruces de la referencia
    fuera de la banda de ruido, saturacion (%) y duracion del tramo. NaN de medida se excluyen."""
    i0, i1 = tramo(datos)
    t, w = datos['t_s'], datos['velocidad_rpm']
    # Excluir la espera inicial y la cola de ceros evita reducir el RMSE solo por
    # registrar mas tiempo detenido. IAE usa los tiempos reales entre muestras;
    # NaN no se interpola ni se convierte en un acierto de seguimiento.
    e = datos['error_rpm'][i0:i1]
    dt = np.diff(t[i0:i1 + 1]) if i1 < len(t) else np.diff(np.append(t[i0:i1], t[i1 - 1]))
    validos = np.isfinite(e)
    nulos = np.flatnonzero((w <= 0) & (np.arange(len(w)) > i0))
    banda = 2 * sigma_rel * datos['referencia_rpm'][i0:i1]
    fuera = np.sign(e[validos & (np.abs(e) > banda)])
    resultado = dict(
        iae=float(np.sum(np.abs(e[validos]) * dt[validos])),
        rmse=float(math.sqrt(np.mean(e[validos] ** 2))),
        sesgo=float(np.mean(e[validos])),
        error_max=float(np.max(np.abs(e[validos]))),
        tiempo_frenado=float(t[nulos[0]] - t[i0]) if len(nulos) else float('nan'),
        cruces=int(np.count_nonzero(np.diff(fuera) != 0)),
        tramo_s=float(t[i1 - 1] - t[i0]),
        w0=float(w[i0]))
    if 'saturado' in datos:
        resultado['saturacion'] = float(100 * np.mean(datos['saturado'][i0:i1]))
    return resultado


def recuperacion(datos, inicio_ms, sigma_rel, previo_s=0.5, seguidas=5):
    """Perturbacion aplicada inicio_ms despues del inicio del frenado. Banda: |e - e_previo| dentro de
    2*sigma_rel*omega_ref. Devuelve el error maximo posterior, si el error salio de la banda y el
    tiempo desde la perturbacion hasta volver a ella durante `seguidas` muestras (NaN si no volvio;
    0 si nunca salio)."""
    i0, i1 = tramo(datos)
    t, e, ref = datos['t_s'], datos['error_rpm'], datos['referencia_rpm']
    t_pert = t[i0] + inicio_ms / 1000
    previo = (t >= t_pert - previo_s) & (t < t_pert) & np.isfinite(e)
    despues = np.flatnonzero((t >= t_pert) & (np.arange(len(t)) < i1))
    if not previo.any() or not len(despues):
        raise ValueError('El tramo no cubre la perturbacion')
    e_pre = float(np.mean(e[previo]))
    # La banda se centra en el error previo, que puede tener sesgo. El primer
    # retorno de cinco muestras no prueba error cero ni permanencia posterior.
    dentro = np.abs(e[despues] - e_pre) < 2 * sigma_rel * ref[despues]
    fuera = np.flatnonzero(~dentro)
    t_rec = 0.0
    if len(fuera):
        t_rec = float('nan')
        for j in range(fuera[0], len(despues) - seguidas + 1):
            if dentro[j:j + seguidas].all():
                t_rec = float(t[despues[j]] - t_pert)
                break
    return dict(error_previo=e_pre, error_max_perturbacion=float(np.nanmax(np.abs(e[despues]))),
                salio_de_banda=bool(len(fuera)), tiempo_recuperacion=t_rec)


def antibloqueo(datos, n=5):
    """Activaciones (flancos de subida de la columna antibloqueo), desaceleracion maxima estimada con
    n muestras (RPM/s) y ultima lectura valida antes de la primera nula."""
    i0, i1 = tramo(datos)
    t, w = datos['t_s'], datos['velocidad_rpm']
    activo = datos.get('antibloqueo', np.zeros_like(w)) > 0
    desacel = (w[:-n] - w[n:]) / (t[n:] - t[:-n])
    nulos = np.flatnonzero((w <= 0) & (np.arange(len(w)) > i0))
    return dict(activaciones=int(np.count_nonzero(activo[1:] & ~activo[:-1]) + int(activo[0])),
                desaceleracion_max=float(np.nanmax(desacel[i0:])) if len(desacel) > i0 else float('nan'),
                ultima_lectura=float(w[nulos[0] - 1]) if len(nulos) else float('nan'))


def resumen(lista):
    """Media y desviacion estandar (muestral) de cada metrica numerica de varias repeticiones."""
    claves = [k for k in lista[0] if isinstance(lista[0][k], (int, float))]
    salida = {}
    for k in claves:
        v = np.array([m[k] for m in lista], dtype=float)
        salida[k] = (float(np.nanmean(v)), float(np.nanstd(v, ddof=1)) if len(v) > 1 else float('nan'))
    salida['n'] = len(lista)
    return salida
