"""Genera los valores, tablas y figuras del artículo desde los datos versionados.

Los resultados numéricos del artículo salen de aquí; los materiales y dimensiones nominales
se documentan por separado con el contexto del grupo. Lee la campaña de
identificación (indice.csv, niveles.json, modelo/) y los ensayos de control (control/), y escribe
en generado/: valores.tex (macros), tablas *.tex y figuras *.pdf.

Uso: python generar.py [--campana identificacion_acrilico_20_40] [--pid PID_m35_..._190141]
Sin --pid toma el primer ensayo PID completo con las ganancias iniciales (caso A).
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import os
import sys

# Figuras reproducibles: sin fecha de creación incrustada, el PDF solo cambia si cambian los datos.
os.environ.setdefault("SOURCE_DATE_EPOCH", "0")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "herramientas"))
import derivados_modelo as der  # noqa: E402  reglas del modelo, comunes con control_pid.py
import metricas_control as met  # noqa: E402  metricas de docs/05 §5.6
DATOS = AQUI.parent / "datos"
GEN = AQUI / "generado"
RPM_A_RAD = 2 * math.pi / 60

plt.rcParams.update({"font.size": 8, "axes.grid": True, "grid.alpha": 0.3, "lines.linewidth": 1.1,
                     "figure.dpi": 150, "savefig.bbox": "tight", "legend.fontsize": 7})
ANCHO = 3.45  # pulgadas: una columna de IEEEtran


def num(x, d=1):
    """Número con coma decimal para LaTeX en español."""
    return f"{x:.{d}f}".replace(".", "{,}")


def leer_csv(ruta):
    with open(ruta, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def columnas(ruta, *nombres):
    filas = leer_csv(ruta)
    return [np.array([float(f[n]) for f in filas]) for n in nombres]


class Macros:
    def __init__(self):
        self.lineas = ["% Generado por generar.py: no editar a mano."]
        self.campana_nombre = ""

    def __setitem__(self, nombre, valor):
        self.lineas.append(f"\\newcommand{{\\{nombre}}}{{{valor}}}")

    def guardar(self, ruta):
        ruta.write_text("\n".join(self.lineas) + "\n", encoding="utf-8")


def repetibilidad(campana, m):
    """Velocidad al cortar el motor por porcentaje, con los ensayos completos del índice."""
    por_motor = {}
    for f in leer_csv(campana / "indice.csv"):
        if f["completo"] == "si" and f["rpm_inicial"]:
            por_motor.setdefault(float(f["motor"]), []).append(float(f["rpm_inicial"]))
    filas = []
    for motor in sorted(por_motor):
        v = np.array(por_motor[motor])
        media, desv = v.mean(), v.std(ddof=1)
        filas.append((motor, len(v), media, desv, v.min(), v.max()))
        clave = "Alto" if motor == max(por_motor) else "Bajo"
        m[f"rep{clave}Motor"] = num(motor, 0)
        m[f"rep{clave}N"] = len(v)
        m[f"rep{clave}Media"] = num(media, 0)
        m[f"rep{clave}Desv"] = num(desv, 0)
        m[f"rep{clave}CV"] = num(100 * desv / media, 1)
        m[f"rep{clave}Min"] = num(v.min(), 0)
        m[f"rep{clave}Max"] = num(v.max(), 0)
    m["ensayosCompletos"] = sum(f[1] for f in filas)
    m["ensayosIntentados"] = len(leer_csv(campana / "indice.csv"))
    return filas


def mesetas(campana, m):
    niveles = json.loads((campana / "niveles.json").read_text(encoding="utf-8"))
    filas = sorted((float(k), v) for k, v in niveles["mesetas_rpm"].items())
    cuerpo = " \\\\\n".join(f"{num(p, 0)} & {num(r, 0)}" for p, r in filas)
    (GEN / "tabla_mesetas.tex").write_text(
        "\\begin{tabular}{@{}cc@{}}\n\\toprule\nMotor (\\% PWM) & Meseta (RPM) \\\\\n\\midrule\n"
        + cuerpo + " \\\\\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")
    mesetas_rpm = dict(filas)
    m["mesetaTreinta"] = num(mesetas_rpm[30.0], 0)
    m["mesetaCuarenta"] = num(mesetas_rpm[40.0], 0)
    m["nivelAltoPct"] = num(niveles["alto"], 0)
    m["nivelBajoPct"] = num(niveles["bajo"], 0)


def caidas(campana, m):
    """Tiempo hasta la primera lectura nula en las caídas libres completas."""
    tiempos = {}
    for f in leer_csv(campana / "indice.csv"):
        if f["grupo"] != "caida_libre" or f["completo"] != "si" or not f["archivo"]:
            continue
        t, w = columnas(campana / f["archivo"], "tiempo_ms", "velocidad_rpm")
        cero = np.flatnonzero(w <= 0)
        if len(cero):
            tiempos.setdefault(f["nivel"], []).append(t[cero[0]] / 1000)
    for nivel, v in tiempos.items():
        clave = "Alto" if nivel == "alto" else "Bajo"
        m[f"caida{clave}T"] = num(np.mean(v), 1)
        m[f"caida{clave}N"] = len(v)


def modelo(campana, m):
    mod = json.loads((campana / "modelo" / "modelo.json").read_text(encoding="utf-8"))
    fr, fz, pid, ident = mod["friccion"], mod["freno"], mod["pid"], mod["identificacion"]
    m["ts"] = num(mod["ts_s"] * 1000, 0)
    m["fricC"] = num(fr["c_rpm_s"], 1)
    m["fricB"] = num(fr["b_1_s"], 4)
    m["contacto"] = num(fz["contacto_observado_deg"], 0)
    m["liberado"] = num(fz["liberado_deg"], 0)
    m["maximo"] = num(fz["maximo_deg"], 0)
    m["dMax"] = num(fz["desaceleraciones_rpm_s"][-1], 0)
    m["dContacto"] = num(fz["desaceleraciones_rpm_s"][0], 0)
    m["tauAlto"] = num(fz["tau_alto_s"] * 1000, 1)
    m["tauBajo"] = num(fz["tau_bajo_s"] * 1000, 0)
    m["tauMedio"] = num(fz["tau_s"] * 1000, 0)
    m["rpmNivelAlto"] = num(fz["rpm_niveles"][0], 0)
    m["rpmNivelBajo"] = num(fz["rpm_niveles"][1], 0)
    for nivel, clave in (("alto", "Alto"), ("bajo", "Bajo")):
        banda = ident["tau"][nivel]["banda_sensibilidad_5pct_s"]
        m[f"tau{clave}BandaMin"] = num(banda[0] * 1000, 0)
        m[f"tau{clave}BandaMax"] = num(banda[1] * 1000, 0)
    m["nAjuste"] = ident["n_ajuste"]
    m["nValidacion"] = ident["n_validacion"]
    m["nCaidas"] = ident["n_caidas"]
    m["kuRpm"] = num(pid["Ku_rpm_s"], 0)
    m["kuRad"] = num(pid["Ku_rad_s2"], 1)
    m["poloSUno"] = num(pid["polos_s"][0], 4)
    m["poloSDos"] = num(pid["polos_s"][1], 3)
    m["poloZUno"] = num(pid["polos_z"][0], 4)
    m["poloZDos"] = num(pid["polos_z"][1], 4)
    cero_z = -pid["numerador_z"][1] / pid["numerador_z"][0]
    m["ceroZ"] = num(cero_z, 4)
    m["valRmse"] = num(mod["validacion_rmse_rpm"], 1)
    # Regla de control_pid.py: tau más lento identificado, wc = 1/(4 tau), Kp = wc/Dmax, Ki = Kp b.
    tau_dis = der.tau_diseno(mod, mod["ts_s"])
    m["disenoWc"] = num(1 / (4 * tau_dis), 3)
    m["razonMuestreo"] = num(2 * math.pi / mod["ts_s"] / (1 / (4 * tau_dis)), 0)
    m["valRmseRel"] = num(100 * mod["validacion_rmse_relativo"], 1)

    # Tabla de la curva de freno.
    filas = zip(fz["angulos_deg"], fz["desaceleraciones_rpm_s"])
    cuerpo = " \\\\\n".join(f"{num(a, 0)} & {num(d, 0)} & {num(d * RPM_A_RAD, 1)}" for a, d in filas)
    (GEN / "tabla_freno.tex").write_text(
        "\\begin{tabular}{@{}ccc@{}}\n\\toprule\n$\\theta$ (°) & $D(\\theta)$ (RPM/s) & (rad/s$^2$) \\\\\n"
        "\\midrule\n" + cuerpo + " \\\\\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")

    # Tabla de validación.
    val = leer_csv(campana / "modelo" / "validacion.csv")
    m["valDifParadaMax"] = num(max(abs(float(f["parada_modelo"]) - float(f["parada_medida"])) for f in val), 2)
    cuerpo = []
    for f in val:
        nombre = Path(f["archivo"]).stem
        nivel = "alto" if "_alto_" in nombre else "bajo"
        cuerpo.append(f"{nivel} & {num(float(f['freno']), 0)} & {num(float(f['rmse']), 0)} & "
                      f"{num(100 * float(f['rmse_relativo']), 1)} & {num(float(f['parada_medida']), 2)} & "
                      f"{num(float(f['parada_modelo']), 2)}")
    (GEN / "tabla_validacion.tex").write_text(
        "\\begin{tabular}{@{}cccccc@{}}\n\\toprule\nNivel & $\\theta$ (°) & RMSE (RPM) & RMSE/$\\omega_0$ (\\%) & "
        "$t_\\text{par}$ med. (s) & $t_\\text{par}$ mod. (s) \\\\\n\\midrule\n"
        + " \\\\\n".join(cuerpo) + " \\\\\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")
    return mod


def figura_freno(mod):
    fz = mod["freno"]
    fig, ax = plt.subplots(figsize=(ANCHO, 1.9))
    ax.plot(fz["angulos_deg"], fz["desaceleraciones_rpm_s"], "o-", ms=3.5, label="$D(\\theta)$ identificada")
    ax.axvline(fz["contacto_observado_deg"], color="0.5", ls=":", lw=0.9)
    ax.text(fz["contacto_observado_deg"] + 0.4, max(fz["desaceleraciones_rpm_s"]) * 0.45, "contacto", fontsize=7)
    ax.set_xlabel("Ángulo del servo $\\theta$ (°)")
    ax.set_ylabel("Desaceleración (RPM/s)")
    ax.legend(loc="lower right")
    fig.savefig(GEN / "fig_freno.pdf")
    plt.close(fig)


def figura_registro(campana, mod):
    """Registro de velocidad del banco a distintas intensidades de freno (nivel alto) y mapa D(theta)."""
    casos = [("caida_libre/caida_alto_m40_f90_r01.csv", "libre (90°)"),
             ("escalones/esc_alto_m40_f140_r01.csv", "140°"),
             ("escalones/esc_alto_m40_f150_r02.csv", "150°"),
             ("freno_maximo/fmax_alto_m40_f159_r01.csv", "159°")]
    fz = mod["freno"]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(ANCHO, 2.5), gridspec_kw={"height_ratios": [1.3, 1]})
    for archivo, etiqueta in casos:
        t, w = columnas(campana / archivo, "tiempo_ms", "velocidad_rpm")
        a1.plot(t / 1000, w, label=etiqueta)
    a1.set_xlim(0, 4)
    a1.set_xlabel("Tiempo desde el corte del motor (s)")
    a1.set_ylabel("RPM")
    a1.legend(ncol=2)
    a2.plot(fz["angulos_deg"], fz["desaceleraciones_rpm_s"], "o-", ms=3.5)
    a2.axvline(fz["contacto_observado_deg"], color="0.5", ls=":", lw=0.9)
    a2.text(fz["contacto_observado_deg"] + 0.4, max(fz["desaceleraciones_rpm_s"]) * 0.45, "contacto", fontsize=7)
    a2.set_xlabel("Ángulo del servo $\\theta$ (°)")
    a2.set_ylabel("$D(\\theta)$ (RPM/s)")
    fig.tight_layout(pad=0.3)
    fig.savefig(GEN / "fig_registro.pdf")
    plt.close(fig)


def figura_validacion(campana, m):
    filas = leer_csv(campana / "modelo" / "validacion_curvas.csv")
    archivos = list(dict.fromkeys(f["archivo"] for f in filas))
    # Última lectura válida antes del primer cero: dónde el disco deja de medirse (detención abrupta).
    ultimas = []
    for archivo in archivos:
        w = [float(f["rpm_medida"]) for f in filas if f["archivo"] == archivo]
        cero = next((i for i, x in enumerate(w) if x <= 0), None)
        if cero:
            ultimas.append(w[cero - 1])
    m["valUltimaMin"] = num(min(ultimas), 0)
    m["valUltimaMax"] = num(max(ultimas), 0)
    fig, ejes = plt.subplots(2, 2, figsize=(ANCHO, 2.5), sharex=False)
    for ax, archivo in zip(ejes.flat, archivos):
        sel = [f for f in filas if f["archivo"] == archivo]
        t = [float(f["t_s"]) for f in sel]
        ax.plot(t, [float(f["rpm_medida"]) for f in sel], ".", ms=2, label="medido")
        ax.plot(t, [float(f["rpm_modelo"]) for f in sel], "-", label="modelo")
        nombre = Path(archivo).stem.split("_")
        med = np.array([float(f["rpm_medida"]) for f in sel])
        mdl = np.array([float(f["rpm_modelo"]) for f in sel])
        usar = med > 0
        rmse = math.sqrt(float(np.mean((med[usar] - mdl[usar]) ** 2)))
        ax.set_title(f"{nombre[1]}, {nombre[3][1:]}°: RMSE {rmse:.0f} RPM", fontsize=7)
        ax.tick_params(labelsize=6)
    ejes[0, 0].legend(fontsize=6)
    for ax in ejes[1]:
        ax.set_xlabel("t desde el freno (s)", fontsize=7)
    for ax in ejes[:, 0]:
        ax.set_ylabel("RPM", fontsize=7)
    fig.tight_layout(pad=0.3)
    fig.savefig(GEN / "fig_validacion.pdf")
    plt.close(fig)


def capturas_control(campana, lote=None):
    import control_pid as ctl
    args = ctl.argumentos().parse_args(["--nombre", campana.name] + (["--lote", lote] if lote else []))
    return ctl.archivos_control(args)


def ensayos_pid(campana, m, pedido, sigma_rel):
    """Tabla de intentos y métricas del ensayo PID de la Sección VI.

    Sin --pid se toma el primer ensayo completo (por fecha) con las ganancias iniciales del modelo
    (sin --kp/--ki/--kd), motor 35 %, rampa 600 RPM/s y Ts 20 ms: el caso A con el diseño de §6.2.
    """
    control = campana / "control"
    intentos, iniciales = [], []
    for ruta in capturas_control(campana):
        d = json.loads(ruta.read_text(encoding="utf-8"))
        motivo = (d.get("fin") or {}).get("motivo") or d.get("error") or "?"
        intentos.append((ruta.stem, bool(d.get("completo")), motivo))
        a = d.get("parametros", {})
        if d.get("completo") and all(a.get(g) is None for g in ("kp", "ki", "kd")) and \
                (float(a.get("motor", 0)), float(a.get("rampa", 0)), a.get("periodo")) == (35.0, 600.0, 20):
            iniciales.append(("_".join(ruta.stem.split("_")[2:4]), ruta.relative_to(control).with_suffix("").as_posix()))
    m["pidIntentos"] = len(intentos)
    m["pidCompletos"] = sum(1 for _, c, _ in intentos if c)
    (GEN / "intentos_pid.csv").write_text(
        "ensayo,completo,motivo\n" + "".join(f"{n},{'si' if c else 'no'},{mo}\n" for n, c, mo in intentos),
        encoding="utf-8")
    nombre = pedido or (min(iniciales)[1] if iniciales else None)
    if pedido and not (control / f"{pedido}.json").exists():
        coincidencias = list(control.rglob(f"{pedido}.json"))
        if len(coincidencias) != 1:
            raise ValueError(f"Ensayo PID ambiguo o ausente: {pedido}")
        nombre = coincidencias[0].relative_to(control).with_suffix("").as_posix()
    if not nombre:
        return None
    d = json.loads((control / f"{nombre}.json").read_text(encoding="utf-8"))
    t, ang, w, ref, err, u = columnas(control / f"{nombre}.csv", "tiempo_ms", "freno_deg", "velocidad_rpm",
                                      "referencia_rpm", "error_rpm", "control_norm")
    t = t / 1000
    # Tramo y métricas de docs/05 §5.6, con el mismo módulo que control_pid.py.
    datos = met.cargar(control / f"{nombre}.csv")
    i0, i1 = met.tramo(datos)
    metricas = met.metricas(datos, sigma_rel)
    e = err[i0:i1]
    nulos = np.flatnonzero((w <= 0) & (np.arange(len(w)) > i0))
    cfg = d["configuracion"]["pid"]
    perfil = d.get("perfil", {})
    m["pidNombre"] = Path(nombre).name.replace("_", "\\_")
    m["pidMotor"] = num(d["parametros"]["motor"], 0)
    m["pidRampa"] = num(cfg["pendiente_rpm_s"], 0)
    m["pidKp"] = num(cfg["kp"] * 1000, 3) + "\\times10^{-3}"
    m["pidKi"] = num(cfg["ki"] * 1000, 3) + "\\times10^{-3}"
    m["pidKd"] = num(cfg["kd"], 0)
    m["pidTf"] = num(cfg["tf_s"] * 1000, 0)
    m["pidMinDeg"] = num(cfg["minimo_deg"], 0)
    m["pidMaxDeg"] = num(cfg["maximo_deg"], 0)
    m["pidDmax"] = num(perfil.get("dmax", float("nan")), 0)
    m["pidWcero"] = num(w[i0], 0)
    m["pidDuracionRampa"] = num(w[i0] / cfg["pendiente_rpm_s"], 1)
    m["pidRmse"] = num(metricas["rmse"], 1)
    m["pidIae"] = num(metricas["iae"], 0)
    m["pidSesgo"] = num(metricas["sesgo"], 0)
    m["pidErrMax"] = num(metricas["error_max"], 0)
    m["pidSat"] = num(metricas["saturacion"], 1)
    # Anticipación que suma el firmware: (pendiente - c - b*omega)/Dmax, recortada a [0, 1] (aplicacion.c).
    base = np.clip((cfg["pendiente_rpm_s"] - perfil["c"] - perfil["b"] * w[i0:i1]) / perfil["dmax"], 0, 1)
    m["pidBaseMin"] = num(float(base.min()), 3)
    m["pidBaseMax"] = num(float(base.max()), 3)
    m["pidBaseMedia"] = num(float(base.mean()), 3)
    m["pidUMedia"] = num(float(u[i0:i1].mean()), 3)
    m["pidCorrP"] = num(cfg["kp"] * float(np.mean(e)) * RPM_A_RAD, 3)
    m["pidUMin"] = num(float(u[i0:i1].min()), 3)
    m["pidUMax"] = num(float(u[i0:i1].max()), 3)
    m["pidAngMin"] = num(float(ang[i0:i1].min()), 1)
    m["pidAngMax"] = num(float(ang[i0:i1].max()), 1)
    m["pidTramo"] = num(metricas["tramo_s"], 2)
    m["pidTparada"] = num(metricas["tiempo_frenado"], 2)
    m["pidUltimaRpm"] = num(w[nulos[0] - 1] if len(nulos) else float("nan"), 0)
    fin = d["fin"]
    m["pidDtMin"] = num(fin["dt_min_us"] / 1000, 2)
    m["pidDtMax"] = num(fin["dt_max_us"] / 1000, 2)
    m["pidPerdidos"] = fin["vencimientos_perdidos"]
    m["pidMuestras"] = fin["producidas"]

    fig, (a1, a2) = plt.subplots(2, 1, figsize=(ANCHO, 2.0), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    a1.plot(t, w, label="$\\omega$ medida")
    a1.plot(t, ref, "--", label="$\\omega_\\text{ref}$")
    a1.axvspan(t[i0], t[i1 - 1], color="0.9", zorder=0)
    a1.set_ylabel("RPM")
    a1.legend()
    a2.plot(t, ang, color="C2")
    a2.set_ylabel("$\\theta$ (°)")
    a2.set_xlabel("Tiempo desde el corte del motor (s)")
    fig.tight_layout(pad=0.3)
    fig.savefig(GEN / "fig_pid.pdf")
    plt.close(fig)
    return cfg, perfil


def lazo_cerrado(mod, cfg, perfil, m):
    """Polos del lazo cerrado nominal: PI discreto del firmware con la planta ZOH de modelo.json.

    Planta en rad/s por unidad de u: |G(z)| = N(z)/D(z). El firmware calcula
    u[k] = Kp e[k] + I[k-1], I[k] = I[k-1] + Ki Ts e[k]  =>  C(z) = Kp + Ki Ts/(z - 1).
    Con e = omega - omega_ref y G < 0, el lazo equivale a realimentación negativa con L = C |G|.
    u está normalizada a la Dmax de cada caso (159° en modelo.json, el máximo elegido en el ensayo),
    por eso la ganancia de la planta se escala por Dmax_caso / Ku.
    """
    ts = mod["ts_s"]
    n = -np.array(mod["pid"]["numerador_z"]) * RPM_A_RAD
    den = np.array(mod["pid"]["denominador_z"])

    def polos(kp, ki, escala=1.0):
        carac = np.polyadd(np.polymul([1, -1], den), np.polymul([kp, -kp + ki * ts], escala * n))
        return np.roots(carac)

    escala_real = perfil["dmax"] / mod["pid"]["Ku_rpm_s"] if cfg else 1.0
    casos = [("diseño (modelo.json)", mod["pid"]["kp"], mod["pid"]["ki"], 1.0)]
    if cfg:
        casos.append(("ensayo real", cfg["kp"], cfg["ki"], escala_real))
    def dominante(kp, ki, p):
        """Mayor |z| sin contar el polo que cancela casi exactamente el cero del PI, z_c = 1 - Ki Ts/Kp."""
        z_c = 1 - ki * ts / kp
        resto = list(p)
        cercano = min(range(len(resto)), key=lambda i: abs(resto[i] - z_c))
        if abs(resto[cercano] - z_c) < 1e-3:
            resto.pop(cercano)
        return max(abs(z) for z in resto), z_c

    filas = []
    for etiqueta, kp, ki, escala in casos:
        p = polos(kp, ki, escala)
        radio, z_c = dominante(kp, ki, p)
        filas.append((etiqueta, kp, ki, p, radio, -ts / math.log(radio), z_c))
    # Barrido nominal de Kp (con Ki = Kp*b, la regla de control_pid.py) para orientar la sintonía.
    b = mod["friccion"]["b_1_s"]
    kp0 = cfg["kp"] if cfg else mod["pid"]["kp"]
    barrido = []
    for factor in (1, 1.5, 2, 5):
        kp, ki = kp0 * factor, kp0 * factor * b
        p = polos(kp, ki, escala_real)
        radio, _ = dominante(kp, ki, p)
        # Amortiguamiento equivalente de los polos complejos: s = ln(z)/Ts, zeta = -Re(s)/|s|.
        zetas = [-np.log(z).real / abs(np.log(z)) for z in p if abs(z.imag) > 1e-6]
        zeta = min(zetas) if zetas else None
        barrido.append((factor, kp, radio, -ts / math.log(radio), zeta, bool(np.all(np.abs(p) < 1)), p))
    real = filas[-1]
    m["clRadioDom"] = num(real[4], 4)
    m["clTauDom"] = num(real[5], 2)
    m["clCeroPI"] = num(real[6], 4)
    m["disenoTauDom"] = num(filas[0][5], 2)
    m["clPolos"] = ",\\ ".join(num(z.real, 4) + (f"{'+' if z.imag >= 0 else '-'}j{num(abs(z.imag), 4)}"
                                                if abs(z.imag) > 1e-6 else "") for z in real[3])
    cuerpo = " \\\\\n".join(f"$\\times{num(f, 1) if f % 1 else int(f)}$ & {num(kp * 1000, 2)} & {num(r, 4)} & {num(tc, 2)} & "
                            f"{num(cx, 2) if cx is not None else 'reales'} & {'sí' if est else 'no'}"
                            for f, kp, r, tc, cx, est, _ in barrido)
    (GEN / "tabla_barrido_kp.tex").write_text(
        "\\begin{tabular}{@{}cccccc@{}}\n\\toprule\n$K_p/K_{p,0}$ & $K_p$ ($10^{-3}$) & $|z|_\\text{dom}$ & "
        "$\\tau_\\text{dom}$ (s) & $\\zeta_\\text{min}$ & Estable \\\\\n"
        "\\midrule\n" + cuerpo + " \\\\\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")

    # Detalle cerca de z = 1, donde están los polos dominantes (el cero de la planta, en z ~ -0,97, queda fuera).
    fig, ax = plt.subplots(figsize=(ANCHO, 2.2))
    ang = np.linspace(-0.2, 0.2, 200)
    ax.plot(np.cos(ang), np.sin(ang), ":", color="0.5", lw=0.8, label="$|z|=1$")
    pz = np.array(mod["pid"]["polos_z"])
    ax.plot(pz.real, pz.imag, "x", ms=6, color="k", label="polos de la planta")
    for i, (factor, *_, p) in enumerate(barrido[:4]):
        ax.plot(p.real, p.imag, "+", ms=7, mew=1.3, color=f"C{i}", label=f"lazo cerrado, $K_{{p,0}}\\times{factor:g}$")
    ax.set_xlim(0.88, 1.005)
    ax.set_ylim(-0.12, 0.12)
    ax.set_xlabel("Re(z)")
    ax.set_ylabel("Im(z)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.25), ncol=2, fontsize=6)
    fig.savefig(GEN / "fig_polos_detalle.pdf")
    plt.close(fig)


def fisica(campana, mod, m):
    """Comprobaciones físicas del modelo, todas desde datos versionados o la hoja de datos citada.

    - Fricción: ajuste de caída libre, residuo y predicción del tiempo de detención libre.
    - Sensor: velocidad mínima medible con el timeout de la configuración.
    - Freno: curvatura de D(theta) frente a una recta y tiempo de viaje del servo (hoja de datos).
    - Ruido de la medición antes del freno, para el término derivativo.
    - Diseño: amortiguamiento de la regla de ganancias y error de rampa sin anticipación.
    """
    c, b = mod["friccion"]["c_rpm_s"], mod["friccion"]["b_1_s"]
    w, a = columnas(campana / "modelo" / "friccion.csv", "rpm", "desaceleracion_rpm_s")
    m["fricN"] = len(w)
    m["fricResStd"] = num(float(np.std(a - (c + b * w), ddof=2)), 0)
    m["fricDecAlto"] = num(c + b * mod["freno"]["rpm_niveles"][0], 0)
    m["fricDecBajo"] = num(c + b * mod["freno"]["rpm_niveles"][1], 0)
    m["fricViscAlto"] = num(100 * b * mod["freno"]["rpm_niveles"][0] / (c + b * mod["freno"]["rpm_niveles"][0]), 0)

    # Caída libre: omega(t) = (w0 + c/b) e^{-bt} - c/b, se anula en t = ln(1 + b w0/c)/b.
    errores, ultimas = [], []
    for f in leer_csv(campana / "indice.csv"):
        if f["grupo"] != "caida_libre" or f["completo"] != "si":
            continue
        t, wl = columnas(campana / f["archivo"], "tiempo_ms", "velocidad_rpm")
        cero = int(np.flatnonzero(wl <= 0)[0])
        ultimas.append(wl[cero - 1])
        # Se compara el tiempo hasta la última lectura válida con el que el modelo tarda en llegar a ella.
        w0, wf = wl[0], wl[cero - 1]
        t_mod = math.log((w0 + c / b) / (wf + c / b)) / b
        errores.append(abs(t_mod - (t[cero - 1] - t[0]) / 1000) / ((t[cero - 1] - t[0]) / 1000))
    m["caidaTErrMedio"] = num(100 * float(np.mean(errores)), 1)
    m["caidaTErrMax"] = num(100 * float(np.max(errores)), 1)
    m["caidaUltimaMin"] = num(min(ultimas), 0)
    m["caidaUltimaMax"] = num(max(ultimas), 0)

    meta = json.loads(next((campana / "caida_libre").glob("*.json")).read_text(encoding="utf-8"))
    timeout_s = meta["configuracion"]["ensayo"]["timeout_ms"] / 1000
    m["timeoutSensor"] = num(timeout_s * 1000, 0)
    m["rpmMinSensor"] = num(60 / (20 * timeout_s), 0)

    # Curvatura de D(theta): recta de mínimos cuadrados sobre los puntos identificados.
    ang = np.array(mod["freno"]["angulos_deg"], float)
    dd = np.array(mod["freno"]["desaceleraciones_rpm_s"], float)
    k, b0 = np.polyfit(ang, dd, 1)
    desv = np.abs(dd - (k * ang + b0))
    m["linK"] = num(k, 0)
    m["linDesvMax"] = num(float(desv.max()), 0)
    m["linDesvAng"] = num(float(ang[np.argmax(desv)]), 0)
    m["linDesvRel"] = num(100 * float(desv[np.argmax(desv)] / dd[np.argmax(desv)]), 0)
    m["pendIni"] = num((dd[1] - dd[0]) / (ang[1] - ang[0]), 0)
    m["pendFin"] = num((dd[-1] - dd[-2]) / (ang[-1] - ang[-2]), 0)

    # Viaje del servo con la velocidad nominal sin carga de la hoja de datos: 0,1 s / 60° [mg90s].
    vel = der.SERVO_S_POR_GRADO
    lib = mod["freno"]["liberado_deg"]
    m["servoViajeContacto"] = num((mod["freno"]["contacto_observado_deg"] - lib) * vel * 1000, 0)
    m["servoViajeMax"] = num((mod["freno"]["maximo_deg"] - lib) * vel * 1000, 0)
    m["servoGradosContacto"] = num(mod["freno"]["contacto_observado_deg"] - lib, 0)

    # Ruido de la medición en los 300 ms previos al freno (residuo de una recta), escalones de ajuste.
    dispersion = der.ruido(campana)
    sigma, sigma_rel = dispersion["absoluto"], dispersion["relativo"]
    m["ruidoRel"] = num(100 * sigma_rel, 1)
    m["ruidoW"] = num(sigma, 0)
    m["ruidoDeriv"] = num(math.sqrt(2) * sigma / mod["ts_s"], 0)

    # Regla de diseño: tau_d = tau más lento, wc = 1/(4 tau_d). Con la cancelación del PI,
    # L(s) = wc/(s(tau s + 1)) y el lazo cerrado tau s^2 + s + wc = 0 tiene zeta = 1/(2 sqrt(tau wc)).
    fz = mod["freno"]
    tau_d = der.tau_diseno(mod, mod["ts_s"])
    wc = 1 / (4 * tau_d)
    m["zetaDiseno"] = num(1 / (2 * math.sqrt(tau_d * wc)), 2)
    m["zetaAlto"] = num(1 / (2 * math.sqrt(fz["tau_alto_s"] * wc)), 1)
    m["zetaMedio"] = num(1 / (2 * math.sqrt(fz["tau_s"] * wc)), 2)
    m["poloDiseno"] = num(1 / (2 * tau_d), 2)
    m["tauLcDiseno"] = num(2 * tau_d, 2)
    m["escalaAlto"] = num(tau_d / max(fz["tau_alto_s"], mod["ts_s"]), 1)
    m["wcAlto"] = num(1 / (4 * max(fz["tau_alto_s"], mod["ts_s"])), 1)
    m["errRampaSinFF"] = num(600 / wc, 0)
    m["wcTs"] = num(wc * mod["ts_s"], 3)
    m["ruidoDerivRel"] = num(math.sqrt(2) * sigma / mod["ts_s"] / dd[-1], 1)
    m["uContacto"] = num(100 * dd[0] / dd[-1], 1)
    return sigma_rel


def planta_zoh(dmax_rad, b, tau, ts):
    """Planta -Dmax/((s+b)(tau s+1)) discretizada con ZOH, igual que zoh() de identificar_csv.m (signo positivo)."""
    pp = 1 / tau
    e1, e2 = math.exp(-b * ts), math.exp(-pp * ts)

    def nz(z):
        return (z - e1) * (z - e2) / (b * pp) + (z - 1) * (z - e2) / (b * (b - pp)) + (z - 1) * (z - e1) / (pp * (pp - b))
    n0 = nz(0)
    n1 = nz(1) - n0
    return dmax_rad / tau * np.array([n1, n0]), np.array([1, -e1 - e2, e1 * e2])


def polos_pi(kp, ki, ts, num_z, den_z):
    """Polos del lazo con el PI del firmware, C(z) = Kp + Ki Ts/(z - 1) (integral por Euler hacia adelante)."""
    return np.roots(np.polyadd(np.polymul([1, -1], den_z), np.polymul([kp, -kp + ki * ts], num_z)))


def polos_pi_con_anticipacion(perfil, tau_s):
    """Linealizacion local, sin saturar, del PI final incluido u_ff(omega).

    La dependencia -b*omega/Dmax de la anticipacion resta b/Dmax al proporcional
    en la ecuacion caracteristica. Kd debe ser cero para este modelo de tercer orden.
    """
    if perfil['kd'] != 0:
        raise ValueError('Este analisis de polos incluye PI, no derivativo')
    dmax_rad = perfil['dmax'] * RPM_A_RAD
    n, d = planta_zoh(dmax_rad, perfil['b'], tau_s, perfil['ts'])
    return polos_pi(perfil['kp'] - perfil['b'] / dmax_rad, perfil['ki'], perfil['ts'], n, d)


def zeta_z(p, ts):
    """Amortiguamiento mínimo y constante de tiempo del polo más lento, vía s = ln(z)/Ts."""
    s = np.log(p.astype(complex)) / ts
    zetas = [-x.real / abs(x) for x in s]
    return min(zetas), -1 / max(x.real for x in s)


def mejoras(campana, mod, sigma_rel, m):
    """Números de diseño de las mejoras: regiones, periodo de 40 ms, antibloqueo y perturbación.

    Mismas reglas que el diseño base (wc = 1/(4 tau), Kp = wc/Dmax, Ki = Kp b), aplicadas a cada caso.
    """
    fz, fr = mod["freno"], mod["friccion"]
    b, c = fr["b_1_s"], fr["c_rpm_s"]
    dmax_rad = fz["desaceleraciones_rpm_s"][-1] * RPM_A_RAD
    tau_b = fz["tau_bajo_s"]
    # Región alta: tau = borde superior de la banda de sensibilidad (tau_alto no queda resuelto).
    tau_r = der.ganancias_region_alta(mod, fz["desaceleraciones_rpm_s"][-1], mod["ts_s"])["tau_s"]
    wc_b, wc_r = 1 / (4 * tau_b), 1 / (4 * tau_r)
    umbral = der.umbral_regiones(mod)
    m["regTau"] = num(tau_r * 1000, 0)
    m["regWc"] = num(wc_r, 2)
    m["regFactor"] = num(wc_r / wc_b, 1)
    m["regUmbral"] = num(umbral, 0)
    m["regHist"] = num(der.HISTERESIS_REGIONES * umbral, 0)
    m["regZetaAlto"] = num(1 / (2 * math.sqrt(fz["tau_alto_s"] * wc_r)), 1)
    m["regTauLc"] = num(2 * tau_r, 2)

    # Periodo de 40 ms frente a 20 ms: misma regla de ganancias, planta ZOH exacta con tau nominal.
    for ts in (0.02, 0.04):
        kp = wc_b / dmax_rad
        n, d = planta_zoh(dmax_rad, b, fz["tau_s"], ts)
        p = list(polos_pi(kp, kp * b, ts, n, d))
        # Se descarta el polo que cancela el cero del PI (z_c = 1 - b Ts), como en lazo_cerrado().
        p.pop(min(range(len(p)), key=lambda i: abs(p[i] - (1 - b * ts))))
        p = np.array(p)
        zeta, tau_lc = zeta_z(p, ts)
        clave = "Veinte" if ts == 0.02 else "Cuarenta"
        m[f"ts{clave}Radio"] = num(max(abs(p)), 4)
        m[f"ts{clave}TauLc"] = num(tau_lc, 2)
        m[f"ts{clave}FaseZoh"] = num(math.degrees(wc_b * ts / 2), 2)
        m[f"ts{clave}PulsosBajo"] = num(fz["rpm_niveles"][1] / 60 * 20 * ts, 1)

    # Antibloqueo: desaceleración estimada con una diferencia de n = 5 muestras (100 ms, el timeout del sensor).
    # El ruido medido es relativo (sigma_rel de la velocidad), así que el margen escala con omega:
    # d_lim(omega, theta) = c + b omega + D(theta) + 3 sqrt(2) sigma_rel omega / (n Ts).
    n_ab, ts = der.ANTIBLOQUEO_MUESTRAS, mod["ts_s"]
    k_ab = der.k_antibloqueo(sigma_rel, ts, n_ab)
    m["abN"] = n_ab
    m["abVentana"] = num(n_ab * ts * 1000, 0)
    m["abK"] = num(k_ab, 2)
    w_ej, th_ej = 300.0, 140.0
    d_ej = float(np.interp(th_ej, fz["angulos_deg"], fz["desaceleraciones_rpm_s"]))
    m["abUmbralEj"] = num(c + b * w_ej + d_ej + k_ab * w_ej, 0)
    m["abMargenEj"] = num(k_ab * w_ej, 0)
    m["abBloqueoEj"] = num(w_ej / (n_ab * ts), 0)
    m["abLiberacion"] = num(der.t_liberacion_ms(mod), 0)

    # Perturbación: escalón de +5° sobre el ángulo que ordena el PID, a 1 s del inicio de la rampa.
    # Equivale a la diferencia de D(theta) entre el ángulo de operación del primer ensayo y +5°.
    base = 136.0
    m["pertGrados"] = num(der.PERTURBACION_DEG, 0)
    m["pertInicio"] = num(der.PERTURBACION_INICIO_MS / 1000, 1)
    m["pertDelta"] = num(der.desaceleracion(mod, base + der.PERTURBACION_DEG) - der.desaceleracion(mod, base), 0)
    m["pertBase"] = num(base, 0)

    # Lazo abierto de la comparación final: ángulo cuya D iguala la desaceleración que la rampa pide a la
    # zapata a la velocidad media de la rampa, D(theta) = alpha - c - b omega0/2 (inversa por interpolación).
    for motor, clave in ((35, "Alto"), (25, "Bajo")):
        w0 = der.meseta(campana, motor)
        m[f"laMotor{clave}"] = motor
        m[f"laW{clave}"] = num(w0, 0)
        m[f"laD{clave}"] = num(600 - c - b * w0 / 2, 0)
        m[f"laAngulo{clave}"] = num(der.angulo_lazo_abierto(mod, w0, 600), 1)
    # Estudio del derivativo: T_d = Kd/Kp en tau_d/2 y tau_d (el cero del PD cancela el polo del actuador en T_d = tau).
    m["tdMedio"] = num(tau_b / 2 * 1000, 0)
    m["tdLento"] = num(tau_b * 1000, 0)


def estudio_ganancias(campana, mod, m):
    """Valores del estudio de sintonía tal como los usa herramientas/control_pid.py.

    Kp de las variantes reales: ganancias de las capturas PID completas a 35 %, 600 RPM/s y 20 ms.
    Ki y Kd de las variantes: derivados_modelo.variantes_estudio (misma fuente que los ensayos).
    """
    kps = set()
    for ruta in capturas_control(campana):
        d = json.loads(ruta.read_text(encoding="utf-8"))
        a = d.get("parametros", {})
        if d.get("completo") and (float(a.get("motor", 0)), float(a.get("rampa", 0)), a.get("periodo")) == (35.0, 600.0, 20):
            kps.add(round(d["perfil"]["kp"], 9))
    kps = sorted(kps)
    m["estKpN"] = len(kps)
    m["estKpBase"] = num(kps[0] * 1000, 3)
    m["estKpAlto"] = num(kps[-1] * 1000, 3)
    m["estKpFactor"] = num(kps[-1] / kps[0], 1)
    variantes = {nombre: (ki, kd) for nombre, _, ki, kd in der.variantes_estudio(mod)}
    ki0 = variantes["BASE"][0]
    m["estKiFactor"] = num(variantes["I4"][0] / ki0, 0)
    m["estTi"] = num(kps[-1] / ki0, 1)
    m["estKdUno"] = num(variantes["D1"][1] * 1e4, 0)
    m["estKdTres"] = num(variantes["D3"][1] * 1e4, 0)
    m["estTdUno"] = num(variantes["D1"][1] / kps[-1] * 1000, 0)
    m["estTdTres"] = num(variantes["D3"][1] / kps[-1] * 1000, 0)


def muestreo(mod, m):
    """Pulsos por periodo y duración de la ventana del estimador (una vuelta, 20 ranuras) por nivel."""
    ts = mod["ts_s"]
    m["ranuras"] = 20
    for rpm, clave in ((mod["freno"]["rpm_niveles"][0], "Alto"), (mod["freno"]["rpm_niveles"][1], "Bajo")):
        pulsos_s = rpm / 60 * 20
        m[f"pulsosTs{clave}"] = num(pulsos_s * ts, 1)
        m[f"vuelta{clave}"] = num(60 / rpm * 1000, 0)
    m["muestrasTauBajo"] = num(mod["freno"]["tau_bajo_s"] / ts, 0)
    m["muestrasTauAlto"] = num(mod["freno"]["tau_alto_s"] / ts, 1)


def metricas_de(rutas, sigma_rel, rampa=None, extra=None):
    """Métricas de varias capturas (CSV) y su resumen media ± desviación."""
    lista = []
    for ruta in rutas:
        datos = met.cargar(ruta, rampa_rpm_s=rampa)
        resultado = met.metricas(datos, sigma_rel)
        if extra:
            resultado.update(extra(datos))
        lista.append(resultado)
    return met.resumen(lista) if lista else None


def celda(resumen, clave, d=0):
    """'media ± desv' en LaTeX; '—' sin datos."""
    if not resumen or clave not in resumen:
        return "—"
    media, desv = resumen[clave]
    texto = num(media, d).replace("-", "$-$", 1)
    return texto + ("" if desv != desv else f" $\\pm$ {num(desv, d)}")


def celda_md(resumen, clave, d=0):
    if not resumen or clave not in resumen:
        return "—"
    media, desv = resumen[clave]
    return f"{media:.{d}f}" + ("" if desv != desv else f" ± {desv:.{d}f}")


def comparar_regiones(campana, modelo, sigma_rel, lote):
    """Compara solo las referencias y los perfiles declarados en el plan de regiones."""
    import control_pid as ctl
    args = ctl.argumentos().parse_args(['--nombre', campana.name, '--lote', lote])
    control = campana / 'control'
    plan = json.loads((ctl.directorio_lote(args) / 'plan_regiones.json').read_text(encoding='utf-8'))
    if hashlib.sha256((campana / 'modelo/modelo.json').read_bytes()).hexdigest() != plan['sha256_modelo']:
        raise ValueError('El modelo difiere del plan de regiones')

    def leer(ruta, mejoras):
        meta = json.loads(ruta.read_text(encoding='utf-8'))
        if not meta.get('completo') or meta.get('perfil') != plan['perfil'] or meta.get('modelo') != modelo or \
                (meta.get('mejoras') or {}) != mejoras or meta.get('lineas_invalidas'):
            return None
        x = met.cargar(ruta.with_suffix('.csv'))
        if len(x['t_s']) != meta['fin']['enviadas'] or meta['fin'].get('vencimientos_perdidos', 0) or \
                not np.all(np.diff(x['t_s']) > 0):
            return None
        return x, met.metricas(x, sigma_rel)

    fijas, regionales, detalle = [], [], []
    for ref in plan['referencias_fijas']:
        ruta = control / ref['json']
        if hashlib.sha256(ruta.read_bytes()).hexdigest() != ref['sha256_json'] or \
                hashlib.sha256(ruta.with_suffix('.csv').read_bytes()).hexdigest() != ref['sha256_csv']:
            raise ValueError('Cambio una referencia de la comparacion por regiones')
        resultado = leer(ruta, {})
        if resultado is None:
            raise ValueError('La referencia no cumple el perfil de regiones')
        fijas.append(resultado[1])
    for ruta in ctl.archivos_control(args):
        resultado = leer(ruta, plan['mejoras'])
        if resultado is None:
            continue
        x, metricas = resultado
        i0, i1 = met.tramo(x)
        region = x['region'][i0:i1]
        saturadas = x['saturado'][i0:i1] > 0
        detalle.append(dict(archivo=ruta.relative_to(control).as_posix(),
                            conmutaciones=int(np.count_nonzero(np.diff(region))),
                            saturadas=int(np.count_nonzero(saturadas)),
                            saturadas_alta=int(np.count_nonzero(saturadas & (region > 0)))))
        regionales.append(metricas)
    return dict(fijo=met.resumen(fijas) if fijas else None,
                regiones=met.resumen(regionales) if regionales else None, ensayos=detalle)


def comparar_perturbacion(campana, modelo, sigma_rel, lote):
    """Referencia congelada y capturas del perfil previsto; separa retorno de seguimiento."""
    import control_pid as ctl
    args = ctl.argumentos().parse_args(['--nombre', campana.name, '--lote', lote])
    control = campana / 'control'
    plan = json.loads((ctl.directorio_lote(args) / 'plan_perturbacion.json').read_text(encoding='utf-8'))
    for ruta, clave in ((campana / 'modelo/modelo.json', 'sha256_modelo'),
                        (control / plan['origen_ganancias'], 'sha256_sintonia')):
        if hashlib.sha256(ruta.read_bytes()).hexdigest() != plan[clave]:
            raise ValueError('Modelo o sintonia difiere del plan de perturbacion')

    def leer(ruta, mejoras):
        meta = json.loads(ruta.read_text(encoding='utf-8'))
        if not meta.get('completo') or meta.get('perfil') != plan['perfil'] or meta.get('modelo') != modelo or \
                (meta.get('mejoras') or {}) != mejoras or meta.get('lineas_invalidas'):
            return None
        x = met.cargar(ruta.with_suffix('.csv'))
        fin = meta['fin']
        if len(x['t_s']) != fin['enviadas'] or fin['producidas'] != fin['enviadas'] or \
                fin.get('vencimientos_perdidos', 0) or not np.all(np.diff(x['t_s']) > 0):
            return None
        return x, met.metricas(x, sigma_rel)

    fijas, perturbadas, detalle = [], [], []
    for ref in plan['referencias_fijas']:
        ruta = control / ref['json']
        if hashlib.sha256(ruta.read_bytes()).hexdigest() != ref['sha256_json'] or \
                hashlib.sha256(ruta.with_suffix('.csv').read_bytes()).hexdigest() != ref['sha256_csv']:
            raise ValueError('Cambio una referencia de la comparacion de perturbacion')
        resultado = leer(ruta, {})
        if resultado is None:
            raise ValueError('La referencia no cumple el perfil de perturbacion')
        fijas.append(resultado[1])
    cfg = plan['mejoras']['perturbacion']
    for ruta in ctl.archivos_control(args):
        resultado = leer(ruta, plan['mejoras'])
        if resultado is None:
            continue
        x, metricas = resultado
        i0, i1 = met.tramo(x)
        posterior = (x['t_s'] >= x['t_s'][i0] + cfg['inicio_ms'] / 1000) & (np.arange(len(x['t_s'])) < i1)
        if not posterior.any() or not np.all(np.isfinite(x['error_rpm'][i0:i1])):
            continue
        # No basta con que el JSON declare el offset: comprobar la columna registrada.
        if 'perturbacion_deg' not in x or not np.any(x['perturbacion_deg'][posterior] == cfg['grados']):
            continue
        recuperacion = met.recuperacion(x, cfg['inicio_ms'], sigma_rel)
        despues_retorno = posterior & (x['t_s'] >= x['t_s'][i0] + cfg['inicio_ms'] / 1000 +
                                       recuperacion['tiempo_recuperacion'])
        fuera = np.abs(x['error_rpm'] - recuperacion['error_previo']) >= 2 * sigma_rel * x['referencia_rpm']
        detalle.append(dict(archivo=ruta.relative_to(control).as_posix(), **recuperacion,
                            fuera_tras_retorno=int(np.count_nonzero(despues_retorno & fuera)),
                            sesgo_posterior=float(np.mean(x['error_rpm'][posterior]))))
        perturbadas.append(metricas)
    return dict(grados=cfg['grados'], fijo=met.resumen(fijas) if fijas else None,
                perturbacion=met.resumen(perturbadas) if perturbadas else None, ensayos=detalle)


def comparar_antibloqueo(campana, modelo, sigma_rel, lote):
    """Compara el perfil congelado y contrasta cada bandera de disparo con el CSV."""
    import control_pid as ctl
    args = ctl.argumentos().parse_args(['--nombre', campana.name, '--lote', lote])
    control = campana / 'control'
    plan = json.loads((ctl.directorio_lote(args) / 'plan_antibloqueo.json').read_text(encoding='utf-8'))
    for ruta, clave in ((campana / 'modelo/modelo.json', 'sha256_modelo'),
                        (control / plan['origen_ganancias'], 'sha256_sintonia')):
        if hashlib.sha256(ruta.read_bytes()).hexdigest() != plan[clave]:
            raise ValueError('Modelo o sintonia difiere del plan de antibloqueo')
    grupos = {'activado': [], 'desactivado': []}
    disparos = []
    cfg = plan['mejoras_activadas']['antibloqueo']
    for ruta in ctl.archivos_control(args):
        meta = json.loads(ruta.read_text(encoding='utf-8'))
        if not meta.get('completo') or meta.get('perfil') != plan['perfil'] or meta.get('modelo') != modelo or \
                meta.get('lineas_invalidas') or meta['parametros']['motor'] != plan['motor_porcentaje']:
            continue
        mejoras = meta.get('mejoras') or {}
        if mejoras == plan['mejoras_activadas']:
            grupo = 'activado'
        elif mejoras == plan['mejoras_desactivadas']:
            grupo = 'desactivado'
        else:
            continue
        x = met.cargar(ruta.with_suffix('.csv'))
        fin = meta['fin']
        if len(x['t_s']) != fin['enviadas'] or fin['producidas'] != fin['enviadas'] or \
                fin.get('vencimientos_perdidos', 0) or not np.all(np.diff(x['t_s']) > 0):
            continue
        i0, i1 = met.tramo(x)
        if not np.all(np.isfinite(x['error_rpm'][i0:i1])):
            continue
        activo = x['antibloqueo'] > 0
        if grupo == 'desactivado' and activo.any():
            raise ValueError('Bandera de antibloqueo en control desactivado')
        if np.any(x['freno_deg'][activo] != plan['perfil']['liberado']) or np.any(x['control_norm'][activo] != 0):
            raise ValueError('Bandera de antibloqueo sin orden de liberacion')
        for i in np.flatnonzero(activo & ~np.r_[False, activo[:-1]]):
            if not i0 <= i < i1:
                continue
            n = cfg['n']
            if i < i0 + n or not np.all(np.isfinite(x['velocidad_rpm'][i-n:i+1])):
                raise ValueError('Disparo sin ventana valida de antibloqueo')
            w = x['velocidad_rpm'][i]
            desaceleracion = (x['velocidad_rpm'][i-n] - w) / (x['t_s'][i] - x['t_s'][i-n])
            limite = (plan['perfil']['c'] + plan['perfil']['b'] * w +
                      der.desaceleracion(modelo, x['freno_deg'][i-1]) + cfg['k'] * w)
            if desaceleracion <= limite:
                raise ValueError('Disparo sin superar umbral de antibloqueo')
            final = i
            while final < len(activo) and activo[final]:
                final += 1
            disparos.append(dict(archivo=ruta.relative_to(control).as_posix(),
                                 tiempo_s=float(x['t_s'][i]), desaceleracion=float(desaceleracion),
                                 umbral=float(limite),
                                 duracion_ms=float(1000 * (x['t_s'][final] - x['t_s'][i]))
                                 if final < len(activo) else float('nan'),
                                 reanudacion=bool(final < i1 and x['control_norm'][final] > 0)))
        grupos[grupo].append(dict(met.metricas(x, sigma_rel), **met.antibloqueo(x, cfg['n'])))
    return dict({clave: met.resumen(valores) if valores else None for clave, valores in grupos.items()},
                disparos=disparos)


def resultados(campana, mod, sigma_rel, lote=None, macros=None, lote_muestreo=None, lote_regiones=None,
               lotes_perturbacion=None, lote_antibloqueo=None):
    """Tablas de sintonía, casos A-F, comparación final y mejoras con las capturas que existan.

    Cuenta capturas con control_pid.cobertura(), la misma regla que las campañas: completas, mismo
    modelo y perfil, sin mejoras activas. Cada tabla se escribe solo si tiene al menos una fila con
    datos; las filas sin capturas muestran '—'. Además deja generado/resultados.md para los docs.
    """
    import control_pid as ctl
    # Un lote sin datos no debe heredar tablas/figuras de la generacion anterior.
    for nombre in ('tabla_sintonia.tex', 'tabla_final.tex', 'fig_final.pdf'):
        (GEN / nombre).unlink(missing_ok=True)
    control = campana / "control"
    args = ctl.argumentos().parse_args(["--nombre", campana.name] + (["--lote", lote] if lote else []))
    def valor(nombre, x, decimales=0):
        if macros is not None:
            macros[nombre] = num(x, decimales)
    md = ["# Resultados de control (generado por articulo/generar.py)", "",
          f"Campaña `{campana.name}`. Media ± desviación entre capturas completas; métricas de "
          "docs/05_control.md §5.6.", ""]

    md += [f"Ámbito: lote `{lote}`." if lote else "Ámbito: históricos; los lotes nuevos se seleccionan con --lote.", ""]

    def rutas(nombres):
        return [control / n.replace(".json", ".csv") for n in nombres]

    # Sintonía: Kp0 (diseño) y variantes del estudio con 1,5·Kp0.
    base = argparse_ns(args, motor=35, rampa=600, periodo=20, max_freno=155)
    configuraciones = {"Kp0": base}
    configuraciones.update(ctl.configuraciones_estudio(args, mod))
    hechos = ctl.cobertura(args, mod, configuraciones)
    filas, filas_md = [], []
    for nombre, cfg in configuraciones.items():
        perfil = ctl.preparar(mod, cfg)
        r = metricas_de(rutas(hechos[nombre]), sigma_rel)
        etiqueta = "Diseño" if nombre == "Kp0" else nombre
        if r:
            clave = {'BASE': 'Base', 'I0': 'Icero', 'I4': 'Icuatro', 'D1': 'Duno', 'D3': 'Dtres'}.get(nombre)
            if clave:
                valor('sin' + clave + 'Iae', r['iae'][0])
                valor('sin' + clave + 'Desv', r['iae'][1])
                valor('sin' + clave + 'CrucesMax', max(met.metricas(met.cargar(p), sigma_rel)['cruces']
                                                     for p in rutas(hechos[nombre])))
        filas.append(f"{etiqueta} & {num(perfil['kp'] * 1e3, 2)} & {num(perfil['ki'] * 1e3, 2)} & "
                     f"{num(perfil['kd'] * 1e4, 0)} & {celda(r, 'iae')} & {celda(r, 'rmse')} & {celda(r, 'sesgo')}")
        filas_md.append(f"| {etiqueta} | {perfil['kp']:.6g} | {perfil['ki']:.6g} | {perfil['kd']:.6g} | "
                        f"{r['n'] if r else 0} | {celda_md(r, 'iae')} | {celda_md(r, 'rmse', 1)} | "
                        f"{celda_md(r, 'sesgo')} | {celda_md(r, 'cruces', 1)} | {celda_md(r, 'saturacion', 1)} |")
    if any(hechos.values()):
        (GEN / "tabla_sintonia.tex").write_text(
            "\\begin{table}[t]\n\\centering\\scriptsize\\setlength{\\tabcolsep}{3pt}\n"
            "\\caption{Sintonía con motor 35\\,\\%, rampa 600~RPM/s y $T_s=20$~ms: media $\\pm$ desviación de "
            "las capturas disponibles. $K_p$, $K_i$ en $10^{-3}$ y $K_d$ en $10^{-4}$ ($u$ por rad/s); IAE en RPM$\\cdot$s; "
            "RMSE y sesgo en RPM.}\n\\label{tab:sintonia}\n\\begin{tabular}{@{}lcccccc@{}}\n\\toprule\n"
            "Variante & $K_p$ & $K_i$ & $K_d$ & IAE & RMSE & Sesgo \\\\\n\\midrule\n"
            + " \\\\\n".join(filas) + " \\\\\n\\bottomrule\n\\end{tabular}\n\\end{table}\n",
            encoding="utf-8")
    md += ["## Sintonía (§6.5)", "", "| Variante | Kp | Ki | Kd | n | IAE (RPM·s) | RMSE (RPM) | Sesgo (RPM) | Cruces | "
           "Saturación (%) |", "|---|---|---|---|---|---|---|---|---|---|", *filas_md, ""]

    # Casos A-F con las ganancias de diseño.
    casos = ctl.cobertura(args, mod)
    md += ["## Casos A-F (§6.5)", "", "| Caso | Motor | Rampa | Ts | n | IAE | RMSE | Sesgo | Frenado (s) | "
           "Saturación (%) |", "|---|---|---|---|---|---|---|---|---|---|"]
    resumen_casos = {}
    for caso, motor, rampa, periodo in ctl.CASOS:
        r = resumen_casos[caso] = metricas_de(rutas(casos[caso]), sigma_rel)
        md.append(f"| {caso} | {motor} % | {rampa} | {periodo} ms | {r['n'] if r else 0} | {celda_md(r, 'iae')} | "
                  f"{celda_md(r, 'rmse', 1)} | {celda_md(r, 'sesgo')} | {celda_md(r, 'tiempo_frenado', 2)} | "
                  f"{celda_md(r, 'saturacion', 1)} |")
    md.append("")

    # Comparación final: PID (ganancias finales o de diseño) y lazo abierto.
    try:
        ganancias = ctl.ganancias_finales(args)
    except ValueError:
        ganancias = None
    if ganancias:
        for clave, decimales in (('kp', 8), ('ki', 9), ('kd', 0)):
            valor('final' + clave.capitalize(), ganancias[clave], decimales)
        eleccion = json.loads((ctl.directorio_lote(args) / 'sintonia.json').read_text(encoding='utf-8'))
        valor('sinReps', eleccion.get('condiciones', {}).get('repeticiones', 3))
        if macros is not None and ganancias['kd'] == 0:
            cfg_final = argparse_ns(args, **ganancias)
            polos = polos_pi_con_anticipacion(ctl.preparar(mod, cfg_final), mod['freno']['tau_s'])
            macros['finalPolos'] = ', '.join(num(p.real, 4) if abs(p.imag) < 1e-8 else
                                            num(p.real, 4) + ('+' if p.imag >= 0 else '-') +
                                            num(abs(p.imag), 4) + r'\,j' for p in sorted(polos, key=lambda p: -p.real))
            valor('finalRadio', max(abs(p) for p in polos), 4)
    final, curvas = {}, {}
    for motor in ctl.FINAL_MOTORES:
        cfg = argparse_ns(args, motor=motor, rampa=ctl.FINAL_RAMPA, periodo=20, max_freno=155)
        if ganancias:
            cfg.kp, cfg.ki, cfg.kd = ganancias["kp"], ganancias["ki"], ganancias["kd"]
        pid = rutas(ctl.cobertura(args, mod, {"x": cfg})["x"])
        abierto = rutas(ctl.cobertura_lazo_abierto(args, mod, motor))
        final[f"PID {motor} %"] = metricas_de(pid, sigma_rel)
        final[f"Lazo abierto {motor} %"] = metricas_de(abierto, sigma_rel, rampa=ctl.FINAL_RAMPA)
        curvas[motor] = (pid, abierto)
        nivel = 'Alto' if motor == ctl.FINAL_MOTORES[0] else 'Bajo'
        for tipo in ('PID', 'Lazo abierto'):
            r = final[f'{tipo} {motor} %']
            if not r:
                continue
            prefijo = 'cmp' + ('Pid' if tipo == 'PID' else 'La') + nivel
            for metrica, sufijo, dec in (('iae', 'Iae', 0), ('rmse', 'Rmse', 1), ('w0', 'W', 0),
                                        ('tiempo_frenado', 'T', 2), ('saturacion', 'Sat', 1)):
                if metrica in r:
                    valor(prefijo + sufijo, r[metrica][0], dec)
            valor(prefijo + 'WDesv', r['w0'][1])
    md += ["## Comparación final (§6.5)", "",
           f"Ganancias: {'finales de control/sintonia.json' if ganancias else 'de diseño (aún no hay sintonia.json)'}.", "",
           "| Condición | n | IAE | RMSE | Sesgo | Frenado (s) | Cruces | Saturación (%) |",
           "|---|---|---|---|---|---|---|---|"]
    for nombre, r in final.items():
        md.append(f"| {nombre} | {r['n'] if r else 0} | {celda_md(r, 'iae')} | {celda_md(r, 'rmse', 1)} | "
                  f"{celda_md(r, 'sesgo')} | {celda_md(r, 'tiempo_frenado', 2)} | {celda_md(r, 'cruces', 1)} | "
                  f"{celda_md(r, 'saturacion', 1)} |")
    md.append("")
    md += ['### Condiciones iniciales de la comparación', '',
           '| Condición | n | RPM al iniciar el frenado (media ± desviación) |', '|---|---|---|']
    for nombre, r in final.items():
        md.append(f"| {nombre} | {r['n'] if r else 0} | {celda_md(r, 'w0')} |")
    md += ['', 'El mismo PWM no garantiza RPM iniciales equivalentes. La saturación de lazo abierto no se registra.', '']
    if all(curvas[m][1] for m in ctl.FINAL_MOTORES):
        filas = [nombre.replace('Lazo abierto', 'LA').replace('%', r'\%') + f" & {r['n'] if r else 0} & {celda(r, 'iae')} & {celda(r, 'rmse')} & "
                 f"{celda(r, 'tiempo_frenado', 2)} & {celda(r, 'cruces', 1)} & {celda(r, 'saturacion', 1)}"
                 for nombre, r in final.items()]
        (GEN / "tabla_final.tex").write_text(
            "\\begin{table}[t]\n\\centering\\footnotesize\\setlength{\\tabcolsep}{2.5pt}\n"
            "\\caption{Lazo abierto (LA) frente a PID, rampa de 600~RPM/s (media $\\pm$ desviación).}\n"
            "\\label{tab:final}\n\\begin{tabular}{@{}lcccccc@{}}\n\\toprule\n"
            "Condición & $n$ & IAE & RMSE & $t_\\text{fren}$ (s) & Cruces & Sat. (\\%) \\\\\n\\midrule\n"
            + " \\\\\n".join(filas) + " \\\\\n\\bottomrule\n\\end{tabular}\n\\end{table}\n", encoding="utf-8")
        figura_final(curvas, sigma_rel)

    # Muestreo: ganancias finales, o perfiles congelados del lote especifico.
    args_muestreo = argparse_ns(args, lote=lote_muestreo or lote)
    if (ctl.directorio_lote(args_muestreo) / 'plan_muestreo.json').exists():
        configs_muestreo = ctl.configuraciones_muestreo(args_muestreo, mod)
    elif lote_muestreo:
        raise ValueError('El lote de muestreo no tiene plan_muestreo.json')
    else:
        configs_muestreo = {}
        for ts in (20, 40):
            cfg = argparse_ns(args, motor=35, rampa=600, periodo=ts, max_freno=155)
            if ganancias:
                cfg.kp, cfg.ki, cfg.kd = ganancias['kp'], ganancias['ki'], ganancias['kd']
            configs_muestreo[f'TS{ts}'] = cfg
    capturas_ts = ctl.cobertura(args_muestreo, mod, configs_muestreo)
    resumen_ts = {caso: metricas_de(rutas(nombres), sigma_rel) for caso, nombres in capturas_ts.items()}
    md += ['## Comparación de periodos', '',
           f"Lote: `{args_muestreo.lote or 'historico'}`. Motor 35 %, rampa 600 RPM/s, máximo 155°.", '']
    for caso, cfg in configs_muestreo.items():
        perfil_ts = ctl.preparar(mod, cfg)
        md.append(f"{caso}: Kp={perfil_ts['kp']:.9g}, Ki={perfil_ts['ki']:.9g}, Kd={perfil_ts['kd']:.9g}, "
                  f"Tf={1000 * perfil_ts['tf_s']:.3f} ms.")
    md += ['', '| Ts (ms) | n | RPM iniciales | IAE | RMSE | Frenado (s) | Cruces | Saturación (%) | Δt observado mín–máx (ms) |',
           '|---|---|---|---|---|---|---|---|---|']
    for caso, nombres in capturas_ts.items():
        r = resumen_ts[caso]
        intervalos = [np.diff(met.cargar(p)['tiempo_ms']) for p in rutas(nombres)]
        dt = f'{min(float(t.min()) for t in intervalos):.3f}–{max(float(t.max()) for t in intervalos):.3f}' if intervalos else '—'
        md.append(f"| {configs_muestreo[caso].periodo} | {r['n'] if r else 0} | {celda_md(r, 'w0')} | "
                  f"{celda_md(r, 'iae')} | {celda_md(r, 'rmse', 1)} | {celda_md(r, 'tiempo_frenado', 2)} | "
                  f"{celda_md(r, 'cruces', 1)} | {celda_md(r, 'saturacion', 1)} | {dt} |")
    md += ['', 'Medias ± desviación; comprobar las RPM iniciales antes de atribuir diferencias al periodo.', '']

    comparacion_regiones = comparar_regiones(campana, mod, sigma_rel, lote_regiones) if lote_regiones else None
    if comparacion_regiones:
        md += ['## Comparación por regiones', '', f'Lote: `{lote_regiones}`; referencias fijas del plan.', '',
               '| Configuración | n | RPM iniciales | IAE | RMSE | Frenado (s) | Cruces | Saturación (%) |',
               '|---|---|---|---|---|---|---|---|']
        for clave, etiqueta in (('fijo', 'Ganancias fijas'), ('regiones', 'Por regiones')):
            r = comparacion_regiones[clave]
            md.append(f"| {etiqueta} | {r['n'] if r else 0} | {celda_md(r, 'w0')} | {celda_md(r, 'iae')} | "
                      f"{celda_md(r, 'rmse', 1)} | {celda_md(r, 'tiempo_frenado', 2)} | "
                      f"{celda_md(r, 'cruces', 1)} | {celda_md(r, 'saturacion', 1)} |")
        md += ['', '| Captura | Conmutaciones dentro del tramo | Muestras saturadas | Saturadas en alta |',
               '|---|---|---|---|']
        for d in comparacion_regiones['ensayos']:
            md.append(f"| {d['archivo']} | {d['conmutaciones']} | {d['saturadas']} | {d['saturadas_alta']} |")
        md += ['', 'Referencias reutilizadas, sin alternar modos en el tiempo; comparación descriptiva.', '']

    comparaciones_perturbacion = []
    for lote_pert in lotes_perturbacion or []:
        comparacion = comparar_perturbacion(campana, mod, sigma_rel, lote_pert)
        comparaciones_perturbacion.append(comparacion)
        md += ['## Perturbación reproducible', '', f'Lote: `{lote_pert}`; offset {comparacion["grados"]:g} grados.', '',
               '| Condición | n | RPM iniciales | IAE | RMSE | Sesgo |', '|---|---|---|---|---|---|']
        for clave, etiqueta in (('fijo', 'Sin perturbación'), ('perturbacion', 'Con perturbación')):
            r = comparacion[clave]
            md.append(f"| {etiqueta} | {r['n'] if r else 0} | {celda_md(r, 'w0')} | {celda_md(r, 'iae')} | "
                      f"{celda_md(r, 'rmse', 1)} | {celda_md(r, 'sesgo')} |")
        md += ['', '| Captura | Error previo (RPM) | Máximo posterior (RPM) | Primer retorno (s) | '
               'Muestras fuera después | Sesgo posterior (RPM) |', '|---|---|---|---|---|---|']
        for d in comparacion['ensayos']:
            retorno = f"{d['tiempo_recuperacion']:.2f}" if math.isfinite(d['tiempo_recuperacion']) else '—'
            md.append(f"| {d['archivo']} | {d['error_previo']:.1f} | {d['error_max_perturbacion']:.1f} | "
                      f"{retorno} | {d['fuera_tras_retorno']} | {d['sesgo_posterior']:.1f} |")
        md += ['', 'Retorno = cinco muestras en la banda del error previo; no equivale a error cero ni '
               'exige permanencia posterior. Referencias anteriores, RPM iniciales distintas: comparación descriptiva.', '']
        sufijo = {2: 'Dos', 3: 'Tres'}.get(comparacion['grados'])
        if sufijo and comparacion['perturbacion']:
            for clave, nombre, decimales in (('iae', 'Iae', 0), ('rmse', 'Rmse', 1), ('w0', 'W', 0)):
                valor(f'pert{sufijo}{nombre}', comparacion['perturbacion'][clave][0], decimales)
            valor(f'pert{sufijo}Reps', comparacion['perturbacion']['n'])

    comparacion_antibloqueo = comparar_antibloqueo(campana, mod, sigma_rel, lote_antibloqueo) if lote_antibloqueo else None
    if comparacion_antibloqueo:
        md += ['## Antibloqueo simplificado', '', f'Lote: `{lote_antibloqueo}`; mismo perfil con y sin PIDA.', '',
               '| Modo | n | RPM iniciales | IAE | RMSE | Sesgo | Frenado (s) | Activaciones |',
               '|---|---|---|---|---|---|---|---|']
        for clave, etiqueta in (('desactivado', 'Desactivado'), ('activado', 'Activado')):
            r = comparacion_antibloqueo[clave]
            md.append(f"| {etiqueta} | {r['n'] if r else 0} | {celda_md(r, 'w0')} | {celda_md(r, 'iae')} | "
                      f"{celda_md(r, 'rmse', 1)} | {celda_md(r, 'sesgo')} | {celda_md(r, 'tiempo_frenado', 2)} | "
                      f"{celda_md(r, 'activaciones', 1)} |")
            if r:
                prefijo = 'abSi' if clave == 'activado' else 'abNo'
                for k, nombre, decimales in (('iae', 'Iae', 0), ('rmse', 'Rmse', 1), ('w0', 'W', 0)):
                    valor(prefijo + nombre, r[k][0], decimales)
                valor(prefijo + 'Reps', r['n'])
        md += ['', '| Captura | Disparo (s) | Desaceleración (RPM/s) | Umbral (RPM/s) | Liberación (ms) | Reanuda PID |',
               '|---|---|---|---|---|---|']
        for d in comparacion_antibloqueo['disparos']:
            md.append(f"| {d['archivo']} | {d['tiempo_s']:.3f} | {d['desaceleracion']:.1f} | {d['umbral']:.1f} | "
                      f"{d['duracion_ms']:.1f} | {'sí' if d['reanudacion'] else 'no'} |")
        if comparacion_antibloqueo['disparos']:
            valor('abLiberacionObs', float(np.mean([d['duracion_ms'] for d in comparacion_antibloqueo['disparos']])))
        md += ['', 'Se verifica orden de liberación, no posición medida ni bloqueo mecánico. RPM iniciales distintas, '
               'causa de las caídas no aislada; comparación descriptiva. La desaceleración máxima general del JSON '
               'puede incluir el cero por timeout y no sustituye la ventana de disparo.', '']

    # Mejoras: resumen de los periodos anteriores y modos con mejoras activas.
    md += ["## Mejoras (§6.7)", "", "| Condición | n | IAE | RMSE | Sesgo | Extra |", "|---|---|---|---|---|---|",
           f"| Ts 20 ms | {resumen_ts['TS20']['n'] if resumen_ts['TS20'] else 0} | "
           f"{celda_md(resumen_ts['TS20'], 'iae')} | {celda_md(resumen_ts['TS20'], 'rmse', 1)} | "
           f"{celda_md(resumen_ts['TS20'], 'sesgo')} | |",
           f"| Ts 40 ms | {resumen_ts['TS40']['n'] if resumen_ts['TS40'] else 0} | "
           f"{celda_md(resumen_ts['TS40'], 'iae')} | {celda_md(resumen_ts['TS40'], 'rmse', 1)} | "
           f"{celda_md(resumen_ts['TS40'], 'sesgo')} | |"]
    for clave, extra, columna in (("regiones", None, None),
                                  ("perturbacion", "recuperacion", "tiempo_recuperacion"),
                                  ("antibloqueo", "antibloqueo", "activaciones")):
        if clave == 'antibloqueo' and comparacion_antibloqueo:
            r = comparacion_antibloqueo['activado']
            md.append(f"| antibloqueo | {r['n'] if r else 0} | {celda_md(r, 'iae')} | "
                      f"{celda_md(r, 'rmse', 1)} | {celda_md(r, 'sesgo')} | ver comparación activado/desactivado |")
            continue
        if clave == 'perturbacion' and comparaciones_perturbacion:
            for c in comparaciones_perturbacion:
                r = c['perturbacion']
                md.append(f"| perturbacion +{c['grados']:g} grados | {r['n'] if r else 0} | "
                          f"{celda_md(r, 'iae')} | {celda_md(r, 'rmse', 1)} | {celda_md(r, 'sesgo')} | "
                          "ver detalle de retornos |")
            continue
        if clave == 'regiones' and comparacion_regiones:
            r = comparacion_regiones['regiones']
            md.append(f"| regiones | {r['n'] if r else 0} | {celda_md(r, 'iae')} | {celda_md(r, 'rmse', 1)} | "
                      f"{celda_md(r, 'sesgo')} | ver comparación por regiones |")
            continue
        con = []
        for ruta in capturas_control(campana, lote):
            d = json.loads(ruta.read_text(encoding="utf-8"))
            if d.get("completo") and clave in (d.get("mejoras") or {}):
                con.append((ruta.with_suffix(".csv"), d["mejoras"]))
        if not con:
            md.append(f"| {clave} | 0 | — | — | — | |")
            continue
        if extra == "recuperacion":
            funcion = lambda datos, p=con[0][1]: met.recuperacion(datos, p["perturbacion"]["inicio_ms"], sigma_rel)  # noqa: E731
        elif extra == "antibloqueo":
            funcion = lambda datos, p=con[0][1]: met.antibloqueo(datos, p["antibloqueo"]["n"])  # noqa: E731
        else:
            funcion = None
        r = metricas_de([c[0] for c in con], sigma_rel, extra=funcion)
        md.append(f"| {clave} | {r['n']} | {celda_md(r, 'iae')} | {celda_md(r, 'rmse', 1)} | {celda_md(r, 'sesgo')} | "
                  + (f"{columna}: {celda_md(r, columna, 2)}" if columna else "") + " |")
    md.append("")
    predicciones = []
    for ruta in ctl.archivos_control(args, '*_prediccion.json'):
        pred = json.loads(ruta.read_text(encoding='utf-8'))
        predicciones.append(f"| {ruta.relative_to(control).as_posix()} | {pred['rmse']:.1f} | "
                            f"{100 * pred['rmse_relativo']:.1f} | {pred['parada_medida']:.2f} | {pred['parada_modelo']:.2f} |")
    if predicciones:
        md += ['## Predicción sobre datos nuevos', '',
               '| JSON | RMSE (RPM) | RMSE relativo (%) | Parada medida (s) | Parada modelo (s) |',
               '|---|---|---|---|---|', *predicciones, '']
    (GEN / "resultados.md").write_text("\n".join(md), encoding="utf-8")


def argparse_ns(args, **valores):
    """Copia de los argumentos de control_pid con algunos valores cambiados."""
    copia = argparse.Namespace(**vars(args))
    for clave, valor in valores.items():
        setattr(copia, clave, valor)
    return copia


def figura_final(curvas, sigma_rel):
    """Una repetición representativa (IAE mediano) de cada condición, por velocidad."""
    fig, ejes = plt.subplots(1, 2, figsize=(ANCHO, 1.8), sharey=False)
    for ax, (motor, (pid, abierto)) in zip(ejes, curvas.items()):
        for rutas, etiqueta, estilo, rampa in ((pid, "PID", "-", None), (abierto, "LA", "-", 600)):
            if not rutas:
                continue
            datos = [met.cargar(r, rampa_rpm_s=rampa) for r in rutas]
            iae = [met.metricas(x, sigma_rel)["iae"] for x in datos]
            x = datos[int(np.argsort(iae)[len(iae) // 2])]
            i0, _ = met.tramo(x)
            t = x["t_s"] - x["t_s"][i0]
            ax.plot(t, x["velocidad_rpm"], estilo, lw=0.9, label=etiqueta)
            ax.plot(t, x["referencia_rpm"], "k--" if etiqueta == "PID" else "k:", lw=0.8,
                    label="Ref. " + etiqueta)
        ax.set_xlim(0, None)
        ax.set_title(f"Motor {motor} %", fontsize=7)
        ax.set_xlabel("t desde el freno (s)", fontsize=7)
        ax.tick_params(labelsize=6)
    ejes[0].set_ylabel("RPM", fontsize=7)
    ejes[0].legend(fontsize=5.5)
    fig.tight_layout(pad=0.3)
    fig.savefig(GEN / "fig_final.pdf")
    plt.close(fig)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--campana", default="identificacion_acrilico_20_40")
    p.add_argument("--pid", default=None, help="nombre del ensayo PID sin extensión")
    p.add_argument("--lote", help="lote de control para las tablas de resultados; omitir usa históricos")
    p.add_argument("--lote-muestreo", help="lote independiente de comparación 20/40 ms")
    p.add_argument("--lote-regiones", help="lote de regiones con referencias explícitas en su plan")
    p.add_argument("--lote-perturbacion", action='append', help="lote de perturbación; se puede repetir")
    p.add_argument("--lote-antibloqueo", help="lote con plan comparativo activado/desactivado")
    args = p.parse_args()
    campana = DATOS / args.campana
    GEN.mkdir(exist_ok=True)
    m = Macros()
    m["campana"] = args.campana.replace("_", "\\_")
    m.campana_nombre = args.campana
    repetibilidad(campana, m)
    mesetas(campana, m)
    caidas(campana, m)
    mod = modelo(campana, m)
    muestreo(mod, m)
    sigma_rel = fisica(campana, mod, m)
    estudio_ganancias(campana, mod, m)
    mejoras(campana, mod, sigma_rel, m)
    figura_freno(mod)
    figura_registro(campana, mod)
    figura_validacion(campana, m)
    cfg, perfil = ensayos_pid(campana, m, args.pid, sigma_rel) or (None, None)
    lazo_cerrado(mod, cfg, perfil, m)
    resultados(campana, mod, sigma_rel, args.lote, macros=m, lote_muestreo=args.lote_muestreo,
               lote_regiones=args.lote_regiones, lotes_perturbacion=args.lote_perturbacion,
               lote_antibloqueo=args.lote_antibloqueo)
    m.guardar(GEN / "valores.tex")
    print(f"generado/ listo ({len(m.lineas) - 1} valores)")


if __name__ == "__main__":
    main()
