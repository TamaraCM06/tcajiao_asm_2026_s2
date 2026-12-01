"""Figuras del modelo calculado en MATLAB, con Matplotlib sin abrir ventanas."""
import csv
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


def generar(carpeta):
    carpeta=Path(carpeta)
    m=json.loads((carpeta/'modelo.json').read_text(encoding='utf-8'))
    with (carpeta/'validacion_curvas.csv').open(encoding='utf-8') as archivo:
        filas=list(csv.DictReader(archivo))
    nombres=list(dict.fromkeys(f['archivo'] for f in filas))
    fig,axs=plt.subplots((len(nombres)+1)//2,2,figsize=(12,7),squeeze=False)
    for ax,nombre in zip(axs.flat,nombres):
        datos=[f for f in filas if f['archivo']==nombre]
        t=[float(f['t_s']) for f in datos]
        ax.plot(t,[float(f['rpm_medida']) for f in datos],'.',label='Medido')
        ax.plot(t,[float(f['rpm_modelo']) for f in datos],label='Modelo')
        ax.set(title=Path(nombre).stem,xlabel='Tiempo desde freno s',ylabel='RPM'); ax.grid(True); ax.legend()
    guardar(fig,carpeta/'validacion.png')
    fr=np.genfromtxt(carpeta/'friccion.csv',delimiter=',',names=True)
    fig,axs=plt.subplots(1,2,figsize=(11,5))
    axs[0].plot(fr['rpm'],fr['desaceleracion_rpm_s'],'.',alpha=.4)
    w=np.linspace(0,max(fr['rpm']),100)
    axs[0].plot(w,m['friccion']['c_rpm_s']+m['friccion']['b_1_s']*w)
    axs[0].set(xlabel='RPM',ylabel='Desaceleracion RPM/s'); axs[0].grid(True)
    axs[1].plot(m['freno']['angulos_deg'],m['freno']['desaceleraciones_rpm_s'],'o-')
    axs[1].set(xlabel='Angulo grados',ylabel='Desaceleracion adicional RPM/s'); axs[1].grid(True)
    guardar(fig,carpeta/'planta.png')
    with (carpeta/'perfiles_tau.csv').open(encoding='utf-8') as archivo: perfiles=list(csv.DictReader(archivo))
    fig,axs=plt.subplots(1,2,figsize=(11,5))
    for ax,nivel in zip(axs,('alto','bajo')):
        datos=[f for f in perfiles if f['nivel']==nivel]
        ax.semilogx([max(1e-5,float(f['tau_s'])) for f in datos],[float(f['costo']) for f in datos])
        ax.set(title=nivel,xlabel='tau s; el punto izquierdo representa tau=0',ylabel='Costo de ajuste'); ax.grid(True)
    guardar(fig,carpeta/'perfiles_tau.png')
    fig,ax=plt.subplots(figsize=(6,5)); t=np.linspace(0,2*np.pi,200)
    ax.plot(np.cos(t),np.sin(t),':'); ax.plot(m['pid']['polos_z'],[0,0],'x',label='Polos')
    num=m['pid']['numerador_z']; ax.plot(-num[1]/num[0],0,'o',label='Cero')
    ax.axis('equal'); ax.grid(True); ax.legend(); guardar(fig,carpeta/'polos_ceros.png')


def guardar(fig,ruta):
    fig.tight_layout(); fig.savefig(ruta,dpi=140); plt.close(fig)


if __name__=='__main__':
    generar(sys.argv[1])
