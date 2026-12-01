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
import uuid
from datetime import datetime
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
RAD = 2 * math.pi / 60
CAMPOS = ['tiempo_ms', 'freno_deg', 'velocidad_rpm', 'referencia_rpm', 'error_rpm', 'control_norm', 'saturado']
CASOS = [('A',35,600,20),('B',35,450,20),('C',35,900,20),('D',30,600,20),('E',25,600,20),('F',35,600,40)]
# Solo se cambia un termino respecto al PI de trabajo. Unidades compatibles con rad/s.
ESTUDIO = [('BASE',0.000209939,0),('I0',0,0),('I4',0.000839756,0),
           ('D1',0.000209939,0.0001),('D3',0.000209939,0.0003)]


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
            # El salto inicial puede cerrar una orden anterior truncada. Solo
            # durante resincronizacion STOP se ignora ese error de delimitacion.
            if orden=='STOP' and texto.startswith('\n') and m.get('motivo') in ('comando_invalido','linea_descartada'):
                continue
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


def sincronizar_parada(placa):
    """STOP es idempotente. Recupera una linea previa truncada y verifica STATUS.
    No se reintentan PIDP ni ENSAYOPID: no son ordenes idempotentes.
    """
    ultimo='sin respuesta'
    for intento in range(3):
        try:
            confirmar_comando(placa,'\nSTOP',1.5)
            placa.enviar('STATUS')
            estado=placa.esperar('estado',1)
            if estado and estado.get('tipo')=='estado' and estado.get('hardware_listo') and \
                    estado.get('motor_porcentaje')==0 and not estado.get('acelerando') and not estado.get('registrando'):
                return estado
            ultimo=f'STATUS no confirma reposo: {estado}'
        except RuntimeError as error:
            ultimo=str(error)
        print(f'  sincronizando parada ({intento+1}/3): {ultimo}')
    raise RuntimeError('No se pudo confirmar la parada y el estado de la placa: '+ultimo)


def leer_fila(texto, anterior=None):
    partes=texto.split(',')
    if len(partes)!=len(CAMPOS):
        raise ValueError(f'{len(partes)} columnas, se esperaban {len(CAMPOS)}')
    fila=[float(v) for v in partes]
    if not all(math.isfinite(fila[j]) for j in (0,1,3,5,6)) or fila[0]<0:
        raise ValueError('Tiempo, angulo, referencia o accion no finitos')
    if anterior is not None and fila[0]<=anterior:
        raise ValueError('Tiempo repetido o fuera de orden')
    if not 0<=fila[5]<=1 or fila[6] not in (0,1):
        raise ValueError('Accion o saturacion fuera del rango')
    # NaN en RPM/error representa falta de medida, no un error de formato.
    return fila


def medir(args, modelo, perfil, ruta):
    from pruebas_pid import Placa
    placa=Placa(args.puerto)
    registro=ruta.with_suffix('.serial.txt').open('x',encoding='utf-8')
    def registrar(linea):
        registro.write(linea.decode('utf-8','backslashreplace')+'\n'); registro.flush()
    placa.observador=registrar
    meta=dict(modelo=modelo, perfil=perfil, parametros=vars(args), eventos=[], configuracion={},
              lineas_invalidas=[], registro_serial=ruta.with_suffix('.serial.txt').name, completo=False)
    filas=[]; fin=None; error=None
    def comando(texto):
        return confirmar_comando(placa,texto)
    try:
        sincronizar_parada(placa)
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
                    try:
                        fila=leer_fila(m,filas[-1][0] if filas else None)
                    except ValueError as exc:
                        meta['lineas_invalidas'].append(dict(linea=m,motivo=str(exc),despues_de_filas=len(filas)))
                        print(f'  Linea serial invalida: {m!r} ({exc}); se conserva en el registro')
                        continue
                    escritor.writerow(m.split(',')); filas.append(fila)
                    if time.monotonic()-ultima>=.1:
                        print(f'  {fila[0]/1000:5.2f} s · real {fila[2]:7.1f} · ref {fila[3]:7.1f} RPM · u {fila[5]:.3f} · freno {fila[1]:.1f}°')
                        ultima=time.monotonic()
            if fin is None: raise RuntimeError('Se agoto la espera sin FIN de la placa')
        meta['fin']=fin
        meta['completo']=bool(filas) and bool(fin.get('completo')) and len(filas)==fin.get('enviadas') and not meta['lineas_invalidas']
        if not meta['completo']:
            raise RuntimeError(f'Captura incompleta: {fin.get("motivo", "sin motivo")}; '
                               f'{len(filas)} filas recibidas / {fin.get("enviadas", "?")} enviadas; '
                               f'{fin.get("vencimientos_perdidos", "?")} muestras perdidas; '
                               f'{len(meta["lineas_invalidas"])} lineas invalidas')
    except (Exception,KeyboardInterrupt) as exc:
        error=str(exc) or 'Cancelado por el operador'; meta['error']=error
    finally:
        try:
            sincronizar_parada(placa)
        except (OSError,RuntimeError) as stop_error:
            meta['error_STOP']=str(stop_error)
        finally:
            placa.serie.close()
            registro.close()
        meta['muestras_recibidas']=len(filas)
        ruta.with_suffix('.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    if error: print('Ensayo interrumpido:',error)
    return filas, 0 if meta['completo'] else 1



def cobertura(args,modelo,configuraciones=None):
    if configuraciones is None:
        configuraciones={}
        for caso,motor,rampa,periodo in CASOS:
            configuracion=argparse.Namespace(**vars(args))
            configuracion.motor,configuracion.rampa,configuracion.periodo=motor,rampa,periodo
            configuraciones[caso]=configuracion
    resultados={caso:[] for caso in configuraciones}
    carpeta=RAIZ/'datos'/args.nombre/'control'
    for ruta in sorted(carpeta.glob('PID_*.json')):
        try:
            meta=json.loads(ruta.read_text(encoding='utf-8'))
            if not meta.get('completo') or meta.get('modelo')!=modelo:
                continue
            a=meta['parametros']; guardado=meta['perfil']
            for caso,configuracion in configuraciones.items():
                if (a['motor'],a['rampa'],a['periodo'])!=(configuracion.motor,configuracion.rampa,configuracion.periodo):
                    continue
                esperado=preparar(modelo,configuracion)
                if not all(math.isclose(guardado[k],esperado[k],rel_tol=1e-9,abs_tol=1e-12)
                           for k in esperado if k!='puntos'):
                    continue
                if np.shape(guardado['puntos'])!=np.shape(esperado['puntos']) or not np.allclose(guardado['puntos'],esperado['puntos'],rtol=1e-9,atol=1e-12):
                    continue
                with ruta.with_suffix('.csv').open(encoding='utf-8') as archivo:
                    filas=list(csv.DictReader(archivo))
                if len(filas)!=meta['fin']['enviadas'] or not filas:
                    continue
                anterior=None
                for fila in filas:
                    valores=leer_fila(','.join(fila[k] for k in CAMPOS),anterior)
                    anterior=valores[0]
                resultados[caso].append(ruta.name)
        except (OSError,ValueError,KeyError,TypeError):
            continue
    return resultados


def campana_estudio(args,modelo):
    configuraciones={}
    for caso,ki,kd in ESTUDIO:
        actual=argparse.Namespace(**vars(args))
        actual.motor,actual.rampa,actual.periodo,actual.max_freno=35,600,20,155
        actual.kp,actual.ki,actual.kd=0.00347449,ki,kd
        actual.caso_estudio=caso
        configuraciones[caso]=actual
    hechos=cobertura(args,modelo,configuraciones)
    for caso,actual in configuraciones.items():
        print(f'{caso}: Kp={actual.kp:g}, Ki={actual.ki:g}, Kd={actual.kd:g}: '
              f'{len(hechos[caso])}/2 completos; faltan {max(0,2-len(hechos[caso]))}')
    if args.listar: return 0
    if not args.puerto: raise ValueError('--estudio requiere puerto para los ensayos reales')
    # Primera pasada en orden, segunda inversa para reducir el efecto del orden.
    for ronda in range(2):
        casos=list(configuraciones)
        if ronda: casos.reverse()
        for caso in casos:
            if len(hechos[caso])>=2: continue
            print(f'\nEstudio {caso}: captura {len(hechos[caso])+1}/2; motor 35 %, rampa 600, Ts 20 ms')
            codigo=ejecutar(configuraciones[caso],modelo)
            if codigo:
                print('Estudio interrumpido; reanudar con el mismo comando --estudio.')
                return codigo
            hechos[caso].append('completada_en_esta_ejecucion')
    print('Estudio completo. Comparar resultados antes de elegir Ki o Kd finales.')
    return 0


def campana(args,modelo):
    hechos=cobertura(args,modelo)
    for caso,motor,rampa,periodo in CASOS:
        print(f'{caso}: motor {motor} %, rampa {rampa} RPM/s, periodo {periodo} ms: '
              f'{len(hechos[caso])}/2 completos; faltan {max(0,2-len(hechos[caso]))}')
    if args.listar:
        return 0
    if not args.puerto:
        raise ValueError('--pendientes requiere puerto para los ensayos reales')
    # Primero recuperar F; no se cambia ninguna ganancia entre casos.
    for caso,motor,rampa,periodo in sorted(CASOS,key=lambda c:c[0]!='F'):
        faltan=max(0,2-len(hechos[caso]))
        for n in range(faltan):
            print(f'\nCaso {caso}, repeticion pendiente {n+1}/{faltan}')
            actual=argparse.Namespace(**vars(args))
            actual.motor,actual.rampa,actual.periodo=motor,rampa,periodo
            codigo=ejecutar(actual,modelo)
            if codigo:
                print('Campana interrumpida; las capturas completas se conservan. Reanudar con --pendientes.')
                return codigo
    print('Campana completa: dos capturas validas por caso.')
    return 0


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--nombre',default='identificacion_acrilico_20_40')
    p.add_argument('--puerto'); p.add_argument('--simular',action='store_true')
    p.add_argument('--pendientes',action='store_true',help='repite solo los casos pendientes de A a F')
    p.add_argument('--listar',action='store_true',help='muestra cobertura de casos sin abrir el puerto')
    p.add_argument('--estudio',action='store_true',help='compara Ki y Kd con Kp fijo y conserva los casos completos')
    p.add_argument('--motor',type=float,default=35); p.add_argument('--rampa',type=float,default=600)
    p.add_argument('--periodo',type=int,default=20); p.add_argument('--max-freno',type=float,default=155)
    for ganancia in ('kp','ki','kd'): p.add_argument('--'+ganancia,type=float)
    p.add_argument('--sin-abrir-grafica',action='store_true'); p.add_argument('--ver',type=Path)
    args=p.parse_args()
    if args.ver: dibujar(args.ver,True); return 0
    modelo=json.loads((RAIZ/'datos'/args.nombre/'modelo/modelo.json').read_text(encoding='utf-8'))
    if args.estudio:
        if args.simular or args.pendientes or any(getattr(args,g) is not None for g in ('kp','ki','kd')):
            p.error('--estudio no se combina con --simular, --pendientes o ganancias manuales')
        if (args.motor,args.rampa,args.periodo,args.max_freno)!=(35,600,20,155):
            p.error('--estudio fija motor 35, rampa 600, periodo 20 y max-freno 155')
        return campana_estudio(args,modelo)
    if args.listar or args.pendientes:
        if args.simular:
            p.error('--listar/--pendientes se refieren a la campana fisica; no usar --simular')
        return campana(args,modelo)
    return ejecutar(args,modelo)


def ejecutar(args,modelo):
    perfil=preparar(modelo,args)
    salida=RAIZ/'datos'/args.nombre/'control'; salida.mkdir(parents=True,exist_ok=True)
    ruta=salida/f'{"Sim" if args.simular else "PID"}_m{args.motor:g}_{datetime.now():%Y%m%d_%H%M%S_%f}_{uuid.uuid4().hex[:8]}.csv'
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
