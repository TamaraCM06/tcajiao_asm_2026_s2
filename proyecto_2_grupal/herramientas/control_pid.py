#!/usr/bin/env python3
"""Ensayo PID real o simulacion con el modelo identificado. No activa hardware en --simular."""
import argparse
import csv
import json
import math
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
RAD = 2 * math.pi / 60
CAMPOS = ['tiempo_ms', 'freno_deg', 'velocidad_rpm', 'referencia_rpm', 'error_rpm', 'control_norm', 'saturado']


def preparar(modelo, args):
    if modelo.get('version') != 2:
        raise ValueError('Primero regenera el modelo: python banco.py modelo --nombre ' + args.nombre)
    f, p = modelo['freno'], modelo['pid']
    ang = np.asarray(f['angulos_deg'], dtype=float)
    fuerza = np.asarray(f['desaceleraciones_rpm_s'], dtype=float)
    if not ang[0] < args.max_freno <= ang[-1]:
        raise ValueError(f'--max-freno debe estar entre {ang[0]:g} (exclusivo) y {ang[-1]:g}')
    if not 0 < args.motor <= 100 or not 10 <= args.periodo <= 100 or not args.rampa > 0:
        raise ValueError('Motor 0..100 (mayor que cero), periodo 10..100 ms y rampa positiva')
    dmax = float(np.interp(args.max_freno, ang, fuerza))
    puntos = [(float(a), float(d/dmax)) for a, d in zip(ang, fuerza) if a < args.max_freno and d > 0]
    puntos.append((args.max_freno, 1.0))
    # La inversa solo admite fuerzas crecientes. Una meseta conserva su extremo final.
    unicos = []
    for a, u in puntos:
        if unicos and u <= unicos[-1][1] + 1e-9:
            unicos[-1] = (a, u)
        else:
            unicos.append((a, u))
    if len(unicos) < 2 or len(unicos) > 16 or dmax <= 0:
        raise ValueError('La curva no permite configurar al menos dos fuerzas distintas')
    tau = max(f['tau_alto_s'], f['tau_bajo_s'], args.periodo/1000)
    wc = 1/(4*tau)
    kp = wc/(dmax*RAD) if args.kp is None else args.kp
    ki = kp*modelo['friccion']['b_1_s'] if args.ki is None else args.ki
    kd = 0 if args.kd is None else args.kd
    if not all(math.isfinite(x) and x >= 0 for x in (kp, ki, kd)) or kp+ki+kd == 0:
        raise ValueError('Ganancias finitas no negativas, al menos una positiva')
    for x in (args.motor, args.rampa, args.max_freno):
        if not math.isfinite(x):
            raise ValueError('Los parametros deben ser finitos')
    return dict(kp=kp, ki=ki, kd=kd, tf_s=max(args.periodo/1000,tau/2),
                c=modelo['friccion']['c_rpm_s'], b=modelo['friccion']['b_1_s'],
                dmax=dmax, puntos=unicos, liberado=f['liberado_deg'], ts=args.periodo/1000,
                pendiente=args.rampa, max_freno=args.max_freno)


def angulo(u, perfil):
    if u <= 0:
        return perfil['liberado']
    return float(np.interp(u, [p[1] for p in perfil['puntos']], [p[0] for p in perfil['puntos']]))


def simular(modelo, perfil, motor):
    """Misma convencion y anti-windup que el nucleo C; planta completa, no solo G(s)."""
    f = modelo['freno']
    niveles = json.loads((RAIZ/'datos'/modelo['_campana']/'niveles.json').read_text(encoding='utf-8'))
    mesetas = niveles.get('mesetas_rpm', {})
    pares = sorted((float(k), float(v)) for k,v in mesetas.items() if math.isfinite(float(v)))
    if pares:
        w = float(np.interp(motor, [p[0] for p in pares], [p[1] for p in pares]))
    else:
        w = float(np.mean(f['rpm_niveles']))
    referencia_inicial = None
    rpm_bajo, rpm_alto = sorted(f['rpm_niveles'])
    tau = float(np.interp(w, [rpm_bajo,rpm_alto], [f['tau_bajo_s'],f['tau_alto_s']]))
    integral = derivada = fuerza = 0.0
    previa = w*RAD
    filas = []
    dt = perfil['ts']/10
    detenido = None
    for k in range(int(60/perfil['ts'])):
        t = k*perfil['ts']
        if t>=0.3 and referencia_inicial is None:
            referencia_inicial=w
            inicio_control=t
        ref=w if referencia_inicial is None else max(0,referencia_inicial-perfil['pendiente']*(t-inicio_control))
        e = (w-ref)*RAD
        alfa = perfil['tf_s']/(perfil['tf_s']+perfil['ts'])
        derivada = alfa*derivada+perfil['kd']/(perfil['tf_s']+perfil['ts'])*(w*RAD-previa)
        previa = w*RAD
        base = max(0,min(1,(perfil['pendiente']-perfil['c']-perfil['b']*w)/perfil['dmax']))
        solicitada = base+perfil['kp']*e+integral+derivada
        activo=referencia_inicial is not None and w>0
        u = max(0,min(1,solicitada)) if activo else 0
        if activo and not ((solicitada>1 and e>0) or (solicitada<0 and e<0)):
            integral += perfil['ki']*perfil['ts']*e
        a = angulo(u,perfil)
        filas.append([t*1000,a,w,ref,w-ref,u,int(u!=solicitada)])
        if w==0:
            if detenido is None: detenido=t
            if t-detenido>=1: break
        for _ in range(10):
            objetivo = 0 if u<=0 else float(np.interp(a,f['angulos_deg'],f['desaceleraciones_rpm_s']))
            fuerza = objetivo if tau<=0 else objetivo+(fuerza-objetivo)*math.exp(-dt/tau)
            w = max(0,w-dt*(perfil['c']+perfil['b']*w+fuerza))
    return filas


def dibujar(ruta, mostrar=False):
    import matplotlib
    matplotlib.use('QtAgg' if mostrar else 'Agg')
    if mostrar: os.environ['QT_API']='pyside6'
    import matplotlib.pyplot as plt
    x=np.genfromtxt(ruta,delimiter=',',names=True)
    x=np.atleast_1d(x); t=x['tiempo_ms']/1000
    fig, ax=plt.subplots(3,1,figsize=(10,8),sharex=True)
    ax[0].plot(t,x['velocidad_rpm'],label='RPM medidas' if 'Sim_' not in ruta.name else 'RPM simuladas')
    ax[0].plot(t,x['referencia_rpm'],'--',label='Referencia'); ax[0].set_ylabel('RPM'); ax[0].legend()
    ax[1].plot(t,x['error_rpm']); ax[1].set_ylabel('Error RPM (real-ref)')
    ax[2].plot(t,x['freno_deg'],label='Orden del servo'); ax[2].set_ylabel('Grados'); ax[2].set_xlabel('Tiempo s')
    for a in ax: a.grid(True,alpha=.3)
    fig.suptitle(ruta.stem); fig.tight_layout()
    if mostrar: plt.show()
    else: fig.savefig(ruta.with_suffix('.png'),dpi=140); plt.close(fig)


def confirmar_comando(placa, texto, timeout_s=2):
    """Espera la confirmacion propia de cada orden, sin confundir eventos con ACK."""
    partes=texto.split()
    orden=partes[0]
    esperado='PID_CONFIG' if orden in ('PID','PIDM','PIDR','PIDF','PIDP') else orden
    placa.enviar(texto)
    limite=time.monotonic()+timeout_s
    while time.monotonic()<limite:
        tipo,m=placa.linea()
        if tipo!='json':
            continue
        if m.get('tipo')=='error':
            raise RuntimeError(f'{texto}: {m.get("motivo",m)}')
        if m.get('tipo')=='listo':
            raise RuntimeError(f'{texto}: la placa se reinicio durante la configuracion')
        if orden=='FRENO':
            if (m.get('tipo')=='evento' and m.get('evento')=='freno' and
                    isinstance(m.get('valor'),(int,float)) and
                    math.isclose(m['valor'],float(partes[1]),rel_tol=0,abs_tol=.001)):
                return m
        elif m.get('tipo')=='ok' and m.get('comando')==esperado:
            return m
    confirmacion='evento freno con el angulo solicitado' if orden=='FRENO' else f'ok {esperado}'
    raise RuntimeError(f'{texto}: sin confirmacion ({confirmacion})')


def medir(args, modelo, perfil, ruta):
    from pruebas_pid import Placa
    placa=Placa(args.puerto)
    meta=dict(modelo=modelo, perfil=perfil, parametros=vars(args), eventos=[], configuracion={}, completo=False)
    filas=[]; fin=None; error=None
    def comando(texto):
        return confirmar_comando(placa,texto)
    try:
        comando('STOP')
        config=placa.configuracion()
        if not all(g in config for g in ('ensayo','sensor','servo','motor')):
            raise RuntimeError('Falta CONFIG de la placa')
        if args.motor>config['motor']['maximo_porcentaje']:
            raise ValueError('Motor supera el limite de la placa')
        if perfil['puntos'][0][0]<config['servo']['minimo_deg'] or args.max_freno>config['servo']['maximo_deg']:
            raise ValueError('Curva fuera de los limites de servo de la placa')
        if perfil['liberado']!=config['servo']['liberado_deg']:
            raise ValueError('El liberado de la placa difiere del modelo')
        comando(f'CONFIG {args.periodo} 60000 100')
        comando(f'FRENO {perfil["liberado"]:g}')
        comando(f'PID {perfil["kp"]:.9g} {perfil["ki"]:.9g} {perfil["kd"]:.9g}')
        comando(f'PIDM {perfil["c"]*RAD:.9g} {perfil["b"]:.9g} {perfil["dmax"]*RAD:.9g}')
        comando(f'PIDR {args.rampa:g} {perfil["puntos"][0][0]:g} {args.max_freno:g}')
        comando(f'PIDF {perfil["tf_s"]*1000:.9g}')
        for a,u in perfil['puntos']: comando(f'PIDP {a:.9g} {u:.9g}')
        print(f'PID rad/s: Kp={perfil["kp"]:.6g}, Ki={perfil["ki"]:.6g}, Kd={perfil["kd"]:.6g}')
        print(f'Motor {args.motor:g} %, rampa {args.rampa:g} RPM/s, freno hasta {args.max_freno:g}°, Ts={args.periodo} ms')
        input('Disco detenido y montaje listo. Enter para iniciar el ensayo PID; Ctrl+C cancela: ')
        if placa.velocidad() not in (0,None): raise RuntimeError('El disco sigue girando')
        placa.enviar(f'ENSAYOPID {args.motor:g} 300')
        limite=time.monotonic()+config['motor']['maximo_impulso_ms']/1000+65
        ultima=0; inicio=None; cabecera=False
        with ruta.open('x',encoding='utf-8',newline='') as archivo:
            escritor=csv.writer(archivo); escritor.writerow(CAMPOS)
            while time.monotonic()<limite:
                tipo,m=placa.linea()
                if tipo=='json':
                    if m.get('tipo')=='error': raise RuntimeError(m.get('motivo',str(m)))
                    if m.get('tipo')=='listo': raise RuntimeError('La placa se reinicio durante el ensayo')
                    if m.get('tipo')=='inicio': inicio=m; meta['inicio']=m
                    elif m.get('tipo')=='configuracion': meta['configuracion'][m['grupo']]=m
                    elif m.get('tipo')=='evento': meta['eventos'].append(m)
                    elif m.get('tipo')=='fin': fin=m; break
                    elif m.get('tipo')=='estabilidad':
                        print(f'  acelerando: {m.get("velocidad_rpm")} RPM · {m.get("lecturas")}/{m.get("requeridas")}')
                elif tipo=='fila':
                    if m==','.join(CAMPOS): cabecera=True; continue
                    if not cabecera: continue
                    try: fila=[float(v) for v in m.split(',')]
                    except ValueError: raise RuntimeError('Fila PID no numerica')
                    if len(fila)!=7 or (filas and fila[0]<=filas[-1][0]): raise RuntimeError('Fila PID invalida')
                    escritor.writerow(m.split(',')); filas.append(fila)
                    if time.monotonic()-ultima>=.1:
                        print(f'  {fila[0]/1000:5.2f} s · real {fila[2]:7.1f} · ref {fila[3]:7.1f} RPM · u {fila[5]:.3f} · freno {fila[1]:.1f}°')
                        ultima=time.monotonic()
            if fin is None: raise RuntimeError('Se agoto la espera sin FIN de la placa')
        meta['fin']=fin
        meta['completo']=bool(filas) and bool(fin.get('completo')) and len(filas)==fin.get('enviadas')
        if not meta['completo']:
            raise RuntimeError(f'Captura incompleta: {fin.get("motivo", "sin motivo")}; '
                               f'{len(filas)} filas recibidas / {fin.get("enviadas", "?")} enviadas; '
                               f'{fin.get("vencimientos_perdidos", "?")} muestras perdidas')
    except (Exception,KeyboardInterrupt) as exc:
        error=str(exc) or 'Cancelado por el operador'; meta['error']=error
    finally:
        try:
            placa.enviar('STOP')
        except OSError as stop_error:
            meta['error_STOP']=str(stop_error)
        finally:
            placa.serie.close()
        meta['muestras_recibidas']=len(filas)
        ruta.with_suffix('.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    if error: print('Ensayo interrumpido:',error)
    return filas, 0 if meta['completo'] else 1


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--nombre',default='identificacion_acrilico_20_40')
    p.add_argument('--puerto'); p.add_argument('--simular',action='store_true')
    p.add_argument('--motor',type=float,default=35); p.add_argument('--rampa',type=float,default=600)
    p.add_argument('--periodo',type=int,default=20); p.add_argument('--max-freno',type=float,default=155)
    for ganancia in ('kp','ki','kd'): p.add_argument('--'+ganancia,type=float)
    p.add_argument('--sin-abrir-grafica',action='store_true'); p.add_argument('--ver',type=Path)
    args=p.parse_args()
    if args.ver: dibujar(args.ver,True); return 0
    modelo=json.loads((RAIZ/'datos'/args.nombre/'modelo/modelo.json').read_text(encoding='utf-8'))
    perfil=preparar(modelo,args)
    salida=RAIZ/'datos'/args.nombre/'control'; salida.mkdir(parents=True,exist_ok=True)
    ruta=salida/f'{"Sim" if args.simular else "PID"}_m{args.motor:g}_{datetime.now():%Y%m%d_%H%M%S_%f}.csv'
    if args.simular:
        modelo['_campana']=args.nombre
        filas=simular(modelo,perfil,args.motor); codigo=0
        with ruta.open('x',encoding='utf-8',newline='') as archivo:
            escritor=csv.writer(archivo); escritor.writerow(CAMPOS); escritor.writerows(filas)
        ruta.with_suffix('.json').write_text(json.dumps(dict(simulacion=True,perfil=perfil,modelo=modelo),indent=2)+'\n',encoding='utf-8')
    else:
        if not args.puerto: p.error('El ensayo real requiere --puerto')
        filas,codigo=medir(args,modelo,perfil,ruta)
    if filas:
        x=np.array(filas); usar=np.isfinite(x[:,4])&(x[:,3]>0)
        print(f'{len(filas)} filas · RMSE seguimiento {np.sqrt(np.mean(x[usar,4]**2)):.1f} RPM · {ruta}')
        dibujar(ruta)
        if not args.sin_abrir_grafica:
            subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--ver',str(ruta)])
    return codigo


if __name__=='__main__':
    raise SystemExit(main())
