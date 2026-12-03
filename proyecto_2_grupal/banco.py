#!/usr/bin/env python3
"""Entrada unica del banco de frenado (ESP32). Pasos completos: docs/03_ejecucion.md

  python banco.py preparar             instala pyserial y pytest en el Python de ESP-IDF (una vez)
  python banco.py compilar             compila el firmware en salidas/firmware
  python banco.py flashear [-p PUERTO] compila y programa la placa
  python banco.py consola  [-p PUERTO] [--nombre escalon]   ensayos y capturas en datos/
  python banco.py pid      [-p PUERTO] [--nombre identificacion]   barrido de velocidad + ensayos del plan
  python banco.py modelo   [--nombre identificacion]   modelo de la planta en MATLAB (u Octave) con esos datos
  python banco.py control  [-p PUERTO] [--simular] ...  ensayo PID, lazo abierto y campanas (docs/05_control.md)
  python banco.py predecir --archivo datos/X.csv   predice con el modelo un ensayo de lazo abierto nuevo
  python banco.py graficar --archivo datos/X.csv [--sin-abrir-grafica]   PNG de una captura
  python banco.py monitor  [-p PUERTO] serie sin filtro (salir con Ctrl+])
  python banco.py menuconfig           cambio temporal; lo vigente va en firmware/sdkconfig.defaults
  python banco.py pruebas              pruebas del firmware en la PC (gcc + pytest)
  python banco.py limpiar              borra salidas/

Todo lo generado queda en salidas/. El puerto se detecta solo si hay una sola placa.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
RAIZ = Path(__file__).resolve().parent
FIRMWARE = RAIZ / "firmware"
SALIDAS = RAIZ / "salidas"
WINDOWS = os.name == "nt"
# Chips USB-serie de las placas ESP32 comunes: CP210x, CH340, FTDI y USB nativo de Espressif.
FABRICANTES_USB = {0x10C4, 0x1A86, 0x0403, 0x303A}


def fallar(mensaje):
    sys.exit(f"banco: {mensaje}")


def buscar_idf():
    """Devuelve (IDF_PATH, IDF_TOOLS_PATH, python del entorno de ESP-IDF) o None."""
    sdks = [os.environ.get("IDF_PATH"), Path.home() / "esp/esp-idf", "C:/Espressif/frameworks/esp-idf-v5.5.5"]
    herramientas = [os.environ.get("IDF_TOOLS_PATH"), Path.home() / ".espressif", "C:/Espressif"]
    sdk = next((Path(r) for r in sdks if r and (Path(r) / "tools/idf.py").is_file()), None)
    for base in (Path(r) for r in herramientas if r):
        binario = "Scripts/python.exe" if WINDOWS else "bin/python"
        pythons = sorted(glob.glob(str(base / "python_env" / "idf5.5_py*_env" / binario)))
        if sdk and pythons:
            return sdk, base, Path(pythons[-1])
    return None


def usar_python_idf(idf):
    """Reejecuta banco.py con el Python de ESP-IDF, que trae pyserial y esptool."""
    # Se compara el entorno, no el ejecutable: en Linux el python del venv es un enlace al del sistema.
    if idf and Path(sys.prefix).resolve() != idf[2].parent.parent.resolve():
        sys.exit(subprocess.run([str(idf[2]), __file__, *sys.argv[1:]]).returncode)


def entorno_idf(idf):
    """Equivale a export.sh/export.ps1, sin tener que activarlo en cada terminal."""
    sdk, herramientas, python = idf
    entorno = dict(os.environ, IDF_PATH=str(sdk), IDF_TOOLS_PATH=str(herramientas),
                   PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    salida = subprocess.run([str(python), str(sdk / "tools/idf_tools.py"), "export", "--format=key-value"],
                            env=entorno, capture_output=True, text=True)
    if salida.returncode:
        fallar(f"no se pudo activar ESP-IDF:\n{salida.stderr.strip()}")
    for linea in salida.stdout.splitlines():
        nombre, _, valor = linea.partition("=")
        if nombre and valor:
            entorno[nombre] = valor.replace("%PATH%", os.environ["PATH"]).replace("$PATH", os.environ["PATH"])
    temporal = entorno.pop("IDF_DEACTIVATE_FILE_PATH", None)
    if temporal:
        Path(temporal).unlink(missing_ok=True)
    return entorno


def rutas_firmware():
    """CMake de ESP-IDF falla con rutas no ASCII (visto en Windows): en ese caso compila una copia."""
    if str(RAIZ).isascii() and " " not in str(RAIZ):
        return FIRMWARE, SALIDAS / "firmware"
    copia = Path(tempfile.gettempdir()) / "asm2_banco"
    shutil.copytree(FIRMWARE, copia / "firmware", dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("build", "sdkconfig", "sdkconfig.old"))
    print(f"banco: la ruta del repo no es ASCII; se compila desde {copia}")
    return copia / "firmware", copia / "salidas"


def idf_py(idf, *argumentos):
    fuente, compilacion = rutas_firmware()
    # ESP-IDF solo aplica sdkconfig.defaults al crear sdkconfig: si los defaults cambiaron despues,
    # se regenera para que la calibracion editada llegue al firmware (menuconfig dura hasta entonces).
    generado, defaults = compilacion / "sdkconfig", fuente / "sdkconfig.defaults"
    if generado.exists() and generado.stat().st_mtime < defaults.stat().st_mtime:
        generado.unlink()
        print("banco: sdkconfig.defaults cambio; se regenera salidas/firmware/sdkconfig")
    orden = [str(idf[2]), str(idf[0] / "tools/idf.py"), "-C", str(fuente), "-B", str(compilacion),
             "-D", f"SDKCONFIG={compilacion / 'sdkconfig'}", *argumentos]
    return subprocess.run(orden, env=entorno_idf(idf)).returncode


def detectar_puerto(pedido):
    if pedido:
        return pedido
    from serial.tools import list_ports
    placas = [p for p in list_ports.comports() if p.vid in FABRICANTES_USB
              or "ttyUSB" in p.device or "ttyACM" in p.device]
    if len(placas) == 1:
        return placas[0].device
    if not placas:
        fallar("no se encontro la placa; conectala o indica -p PUERTO (ej. /dev/ttyUSB0, COM5)")
    fallar("hay varias placas; indica -p con una de: " + ", ".join(p.device for p in placas))


def buscar_matlab():
    """MATLAB en el PATH o en sus rutas de instalacion habituales; si no, GNU Octave."""
    encontrado = shutil.which("matlab")
    if encontrado:
        return encontrado, "matlab"
    patrones = ["/usr/local/MATLAB/R*/bin/matlab", "/opt/MATLAB/R*/bin/matlab", str(Path.home() / "MATLAB/R*/bin/matlab"),
                "C:/Program Files/MATLAB/R*/bin/matlab.exe", "/Applications/MATLAB_R*.app/bin/matlab"]
    for patron in patrones:
        rutas = sorted(glob.glob(patron))
        if rutas:
            return rutas[-1], "matlab"
    octave = shutil.which("octave-cli") or shutil.which("octave")
    return (octave, "octave") if octave else (None, None)


def construir_modelo(nombre):
    """Corre herramientas/modelo_planta.m sobre datos/<nombre> sin abrir la interfaz."""
    carpeta = RAIZ / "datos" / nombre
    if not (carpeta / "indice.csv").exists():
        fallar(f"no hay {carpeta / 'indice.csv'}: primero python banco.py pid")
    programa, tipo = buscar_matlab()
    if not programa:
        fallar("no se encontro MATLAB ni Octave; abrir MATLAB y correr modelo_planta en herramientas/")
    orden = (f"addpath('{(RAIZ / 'herramientas').as_posix()}'); "
             f"modelo_planta('{carpeta.as_posix()}');")
    if tipo == "matlab":
        argumentos = [programa, "-batch", orden]
    else:
        argumentos = [programa, "--no-gui", "--eval", orden]
    print(f"banco: {tipo} → datos/{nombre}/modelo/")
    resultado = subprocess.run(argumentos).returncode
    if resultado == 0:
        idf = buscar_idf()
        python = str(idf[2]) if idf else sys.executable
        resultado = subprocess.run([python, str(RAIZ/'herramientas/graficas_modelo.py'),
                                    str(carpeta/'modelo')], env=dict(os.environ,PYTHONUTF8='1')).returncode
    return resultado


def main():
    opciones = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    opciones.add_argument("accion", choices=["preparar", "compilar", "flashear", "consola", "monitor", "graficar",
                                             "pid", "modelo", "control", "predecir", "menuconfig", "pruebas", "limpiar"])
    opciones.add_argument("-p", "--puerto")
    opciones.add_argument("--nombre", default="ensayo", help="prefijo de las capturas en datos/")
    opciones.add_argument("--archivo", type=Path, help="CSV para la accion graficar")
    opciones.add_argument("--sin-abrir-grafica", action="store_true", help="guarda el PNG sin abrir el visor")
    opciones.add_argument("--plan", help="pid: CSV del plan (por defecto herramientas/plan_identificacion.csv)")
    opciones.add_argument("--alto", help="pid: %% de motor de la velocidad alta (omite el barrido)")
    opciones.add_argument("--bajo", help="pid: %% de motor de la velocidad baja (omite el barrido)")
    opciones.add_argument("--motor", type=float, nargs="+", help="pid: porcentajes del barrido (20..40)")
    opciones.add_argument("--simular", action="store_true", help="control: simulacion sin conectar hardware")
    opciones.add_argument("--pendientes", action="store_true", help="control: ejecutar casos A-F pendientes")
    opciones.add_argument("--listar", action="store_true", help="control: mostrar casos completos y pendientes sin placa")
    opciones.add_argument("--estudio", action="store_true", help="control: estudiar Ki y Kd manteniendo Kp fijo")
    opciones.add_argument("--muestreo", action="store_true", help="control: comparar periodos 20 y 40 ms")
    opciones.add_argument("--ganancias-de", help="control: lote con las ganancias finales para --muestreo")
    opciones.add_argument("--final", action="store_true", help="control: lazo abierto y PID a 35 y 25 %%, 3 repeticiones")
    opciones.add_argument("--etiqueta", help="control: texto que se agrega al nombre de la captura")
    opciones.add_argument("--lote", help="control: lote independiente en control/lotes/<lote>/")
    opciones.add_argument("--repeticiones", type=int, default=3, help="control: repeticiones por variante de --estudio o --muestreo")
    opciones.add_argument("--lazo-abierto", type=float, nargs="?", const=0.0, default=None, metavar="GRADOS",
                          help="control: freno fijo (sin valor, el angulo de la rampa)")
    opciones.add_argument("--regiones", action="store_true", help="control: ganancias por region de velocidad")
    opciones.add_argument("--perturbacion", type=float, metavar="GRADOS", help="control: roce extra sobre el PID")
    opciones.add_argument("--perturbacion-inicio", type=float, metavar="MS", help="control: inicio de la perturbacion")
    opciones.add_argument("--antibloqueo", action="store_true", help="control: antibloqueo simplificado")
    opciones.add_argument("--rampa", type=float, default=600, help="control: pendiente descendente en RPM/s")
    opciones.add_argument("--periodo", type=int, default=20, help="control: periodo de muestreo en ms")
    opciones.add_argument("--max-freno", type=float, default=155, help="control: maximo angulo del ensayo")
    for ganancia in ("kp", "ki", "kd"):
        opciones.add_argument("--"+ganancia, type=float, help="control: ganancia para rad/s")
    args = opciones.parse_args()
    if args.accion=='control' and args.simular and (args.listar or args.pendientes):
        opciones.error('--simular no se combina con --listar o --pendientes')
    if args.accion == "pid" and (args.alto is None) != (args.bajo is None):
        opciones.error("pid requiere --alto y --bajo juntos")

    if args.accion == "limpiar":
        shutil.rmtree(SALIDAS, ignore_errors=True)
        print("salidas/ borrada")
        return 0
    if args.accion == "modelo":
        return construir_modelo(args.nombre if args.nombre != "ensayo" else "identificacion")
    idf = buscar_idf()
    if not idf and args.accion not in ("pruebas", "graficar", "predecir"):
        fallar("no se encontro ESP-IDF 5.5 ni su entorno de Python; revisar docs/03_ejecucion.md")
    usar_python_idf(idf)
    entorno = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")

    if args.accion == "predecir":
        if not args.archivo:
            opciones.error("predecir requiere --archivo datos/<campaña>/<grupo>/<captura>.csv")
        orden = [sys.executable, str(RAIZ / "herramientas/predecir.py"), str(args.archivo.resolve()),
                 *(["--nombre", args.nombre] if args.nombre != "ensayo" else []),
                 *([] if args.sin_abrir_grafica else ["--abrir"])]
        return subprocess.run(orden, env=entorno).returncode

    if args.accion == "control":
        if args.motor and len(args.motor)!=1:
            opciones.error("control acepta un unico --motor")
        nombre=args.nombre if args.nombre!="ensayo" else "identificacion_acrilico_20_40"
        orden=[sys.executable,str(RAIZ/"herramientas/control_pid.py"),"--nombre",nombre,
               "--motor",str(args.motor[0] if args.motor else 35),"--rampa",str(args.rampa),
               "--periodo",str(args.periodo),"--max-freno",str(args.max_freno),
               "--repeticiones",str(args.repeticiones)]
        if args.lote:
            orden += ["--lote",args.lote]
        if args.ganancias_de:
            orden += ["--ganancias-de",args.ganancias_de]
        if args.listar:
            orden += ["--listar"]
        elif args.simular:
            orden += ["--simular"]
        else:
            orden += ["--puerto",detectar_puerto(args.puerto)]
        for bandera in ("pendientes", "estudio", "final", "muestreo", "regiones", "antibloqueo"):
            if getattr(args, bandera):
                orden += ["--" + bandera]
        if args.etiqueta:
            orden += ["--etiqueta", args.etiqueta]
        if args.lazo_abierto is not None:
            orden += ["--lazo-abierto"] + ([f"{args.lazo_abierto:g}"] if args.lazo_abierto else [])
        if args.perturbacion is not None:
            orden += ["--perturbacion", f"{args.perturbacion:g}"]
        if args.perturbacion_inicio is not None:
            orden += ["--perturbacion-inicio", f"{args.perturbacion_inicio:g}"]
        for ganancia in ("kp","ki","kd"):
            if getattr(args,ganancia) is not None: orden += ["--"+ganancia,str(getattr(args,ganancia))]
        if args.sin_abrir_grafica: orden += ["--sin-abrir-grafica"]
        return subprocess.run(orden,env=entorno).returncode

    if args.accion == "preparar":
        return subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(RAIZ / "requirements.txt")]).returncode
    if args.accion == "compilar":
        return idf_py(idf, "build")
    if args.accion == "menuconfig":
        return idf_py(idf, "menuconfig")
    if args.accion == "flashear":
        return idf_py(idf, "-p", detectar_puerto(args.puerto), "flash")
    if args.accion == "monitor":
        _, compilacion = rutas_firmware()
        return subprocess.run([sys.executable, "-m", "esp_idf_monitor", "-p", detectar_puerto(args.puerto),
                               "--eol", "LF", str(compilacion / "asm2_registrador.elf")], env=entorno).returncode
    if args.accion == "consola":
        return subprocess.run([sys.executable, str(RAIZ / "herramientas/consola.py"), "--puerto",
                               detectar_puerto(args.puerto), "--nombre", args.nombre,
                               *(["--sin-abrir-grafica"] if args.sin_abrir_grafica else [])], env=entorno).returncode
    if args.accion == "graficar":
        if args.archivo is None:
            opciones.error("graficar requiere --archivo RUTA.csv")
        return subprocess.run([sys.executable, str(RAIZ / "herramientas/graficas_captura.py"),
                               str(args.archivo.resolve()), *([] if args.sin_abrir_grafica else ["--abrir"])],
                              env=entorno).returncode
    if args.accion == "pid":
        orden = [sys.executable, str(RAIZ / "herramientas/campana_identificacion.py"), "--puerto", detectar_puerto(args.puerto),
                 "--nombre", args.nombre if args.nombre != "ensayo" else "identificacion"]
        orden += ["--plan", args.plan] if args.plan else []
        orden += ["--motor", *[f"{motor:g}" for motor in args.motor]] if args.motor else []
        orden += ["--alto", args.alto, "--bajo", args.bajo] if args.alto and args.bajo else []
        resultado = subprocess.run(orden, env=entorno).returncode
        if resultado == 0 and input("\nTodos los ensayos completos. ¿Construir el modelo ahora? [Enter = si, n = no] ")\
                .strip().lower() != "n":
            return construir_modelo(orden[orden.index("--nombre") + 1])
        return resultado
    if args.accion == "pruebas":
        try:
            import pytest  # noqa: F401
        except ImportError:
            fallar("falta pytest: python banco.py preparar")
        return subprocess.run([sys.executable, "-m", "pytest", str(FIRMWARE / "tests"), "-q", "-p", "no:cacheprovider",
                               f"--basetemp={SALIDAS / 'pruebas'}"], env=entorno).returncode
    return 1


if __name__ == "__main__":
    sys.exit(main())
