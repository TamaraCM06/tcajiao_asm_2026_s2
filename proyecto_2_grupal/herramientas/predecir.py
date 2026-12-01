#!/usr/bin/env python3
"""Predice con modelo.json un ensayo de lazo abierto nuevo y lo compara con lo medido (docs/06 §6.7).

Misma solucion cerrada que identificar_csv.m: friccion de Coulomb y viscosa, freno D(theta) con
respuesta de primer orden y tau del nivel de velocidad mas cercano. El RMSE usa las lecturas
positivas desde el cambio de angulo, igual que la validacion de la campana.
Uso: python predecir.py datos/<campana>/<grupo>/<captura>.csv [--nombre campana] [--abrir]
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import derivados_modelo as der  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]


def respuesta(t, w0, tau, c, b):
    """Trayectoria libre y respuesta unitaria del freno (funcion base() de identificar_csv.m)."""
    e = np.exp(-b * t)
    libre = w0 * e + c * np.expm1(-b * t) / b
    h = -np.expm1(-b * t) / b
    if tau > 0:
        p = 1 / tau
        h = h - t * e if abs(b - p) < 1e-6 else h - (np.exp(-p * t) - e) / (b - p)
    return libre, h


def predecir(ruta_csv, modelo):
    """Prediccion desde el cambio de angulo; devuelve metricas y las series para graficar."""
    x = np.atleast_1d(np.genfromtxt(ruta_csv, delimiter=',', names=True))
    angulos = x['freno_deg']
    cambios = np.flatnonzero(angulos != angulos[0])
    if not len(cambios):
        raise ValueError('La captura no tiene cambio de angulo (no es un ensayo de lazo abierto)')
    k = int(cambios[0])
    t = (x['tiempo_ms'][k:] - x['tiempo_ms'][k]) / 1000
    w = x['velocidad_rpm'][k:]
    w0, theta = float(w[0]), float(angulos[-1])
    f, fr = modelo['freno'], modelo['friccion']
    if not f['angulos_deg'][0] <= theta <= f['angulos_deg'][-1]:
        raise ValueError(f'El angulo {theta:g} esta fuera de la curva identificada')
    alto, bajo = f['rpm_niveles']
    nivel = 'alto' if abs(w0 - alto) <= abs(w0 - bajo) else 'bajo'
    tau = f[f'tau_{nivel}_s']
    libre, h = respuesta(t, w0, tau, fr['c_rpm_s'], fr['b_1_s'])
    modelado = np.maximum(0, libre - der.desaceleracion(modelo, theta) * h)
    usar = np.isfinite(w) & (w > 0)
    rmse = math.sqrt(float(np.mean((w[usar] - modelado[usar]) ** 2)))

    def parada(serie):
        nulos = np.flatnonzero(serie <= 0)
        return float(t[nulos[0]]) if len(nulos) else float('nan')
    return dict(angulo_deg=theta, w0_rpm=w0, nivel=nivel, tau_s=tau, rmse=rmse, rmse_relativo=rmse / w0,
                parada_medida=parada(w), parada_modelo=parada(modelado)), t, w, modelado


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('archivo', type=Path)
    p.add_argument('--nombre', default='identificacion_acrilico_20_40', help='campana con modelo/modelo.json')
    p.add_argument('--abrir', action='store_true', help='muestra la figura en una ventana')
    args = p.parse_args()
    modelo = json.loads((RAIZ / 'datos' / args.nombre / 'modelo/modelo.json').read_text(encoding='utf-8'))
    resultado, t, w, modelado = predecir(args.archivo, modelo)
    print(f'{args.archivo.name}: freno {resultado["angulo_deg"]:g}°, w0 {resultado["w0_rpm"]:.0f} RPM, '
          f'nivel {resultado["nivel"]} (tau {resultado["tau_s"] * 1000:.0f} ms)')
    print(f'RMSE {resultado["rmse"]:.1f} RPM ({100 * resultado["rmse_relativo"]:.1f} % de w0) · parada medida '
          f'{resultado["parada_medida"]:.2f} s, modelo {resultado["parada_modelo"]:.2f} s')
    import matplotlib
    matplotlib.use('QtAgg' if args.abrir else 'Agg')
    if args.abrir:
        os.environ['QT_API'] = 'pyside6'
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(t, w, '.', ms=3, label='Medido')
    ax.plot(t, modelado, '-', label='Modelo')
    ax.set_xlabel('Tiempo desde el freno (s)')
    ax.set_ylabel('RPM')
    ax.set_title(f'{args.archivo.stem}: RMSE {resultado["rmse"]:.0f} RPM')
    ax.grid(True, alpha=.3)
    ax.legend()
    fig.tight_layout()
    salida = args.archivo.with_name(args.archivo.stem + '_prediccion.png')
    fig.savefig(salida, dpi=140)
    salida.with_suffix('.json').write_text(json.dumps(resultado, indent=2) + '\n', encoding='utf-8')
    print(f'Figura y resultado: {salida.name}, {salida.with_suffix(".json").name}')
    if args.abrir:
        plt.show()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
