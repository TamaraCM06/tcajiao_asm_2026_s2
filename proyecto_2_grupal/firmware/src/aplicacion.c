#include "comandos.h"
#include "conversion_freno.h"
#include "hardware.h"
#include "motor.h"
#include "pid_controller.h"
#include "protocolo_serial.h"
#include "reloj_registro.h"
#include "sensor_optico.h"
#include "servo_freno.h"
#include "esp_app_desc.h"
#include "driver/ledc.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include <inttypes.h>
#include <math.h>
#include <stdio.h>

/* Coordinacion del ensayo: reposo -> aceleracion -> registro -> cierre -> reposo.
 * Solo app_main cambia estas fases. La ISR aporta flancos, el timer notifica y
 * los trabajadores de UART/servo atienden sus colas sin ejecutar el controlador. */
static configuracion_hardware_t montaje;
static configuracion_ensayo_t ensayo;
static reloj_registro_t reloj;
static esp_timer_handle_t temporizador;
static TaskHandle_t tarea_aplicacion;
static bool hardware_listo;
static const char *motivo_hardware = "no_inicializado";
static bool registrando;
static bool cerrando;
static bool cierre_correcto;
static const char *motivo_cierre;
static uint32_t muestras_enviadas;
static uint32_t numero_ensayo;
static uint32_t pulsos_rechazados_iniciales;
static uint32_t pulsos_rechazados_finales;
static int64_t tiempo_fin_us;
static estado_velocidad_t estado_sensor_anterior;

/* ENSAYO automatico: exige una banda estable de RPM, corta el motor,
 * empieza a registrar y aplica el freno tras la espera pedida. */
#define ESTABILIDAD_TOLERANCIA_RELATIVA 0.07
#define ESTABILIDAD_LECTURAS_REQUERIDAS 5
#define ESTABILIDAD_PERIODO_LECTURA_US 500000
#define ENSAYO_ESPERA_MAXIMA_MS 10000
static bool acelerando;
static bool freno_pendiente;
static double freno_automatico_deg;
static uint32_t espera_freno_ms;
static double velocidad_referencia_estabilidad_rpm = NAN;
static uint32_t lecturas_estables;
static int64_t ultima_lectura_estabilidad_us = -1;
static int64_t ultimo_pulso_estabilidad_us = -1;
static int64_t inicio_aceleracion_us;
static int64_t ultimo_diagnostico_estabilidad_us = -1;

#define RPM_A_RAD_S (0.10471975511965977)
#define PID_PUNTOS_MAXIMOS 16
/* El protocolo y el CSV muestran RPM; el nucleo PID usa rad/s, segundos y u en
 * [0,1]. PIDM ya entrega c y Dmax en rad/s^2, y b en 1/s. La tabla PIDP asocia
 * angulos con D(theta)/Dmax; u no es un porcentaje de giro del servo. */
static pid_controlador_t controlador;
static bool modo_pid, pid_ganancias_listas, pid_modelo_listo, pid_rampa_lista;
static double pid_kp, pid_ki, pid_kd, pid_tf_s = 0.04;
static double pid_c, pid_b, pid_dmax, pid_pendiente_rpm_s, pid_min_deg, pid_max_deg;
static double pid_angulos[PID_PUNTOS_MAXIMOS], pid_fracciones[PID_PUNTOS_MAXIMOS];
static unsigned pid_puntos;
static bool pid_fin_pendiente;
static int64_t pid_inicio_us = -1, pid_ultima_us = -1, pid_cero_us = -1, pid_invalida_us = -1;
static double pid_w0_rpm, pid_referencia_rpm, pid_error_rpm, pid_u;
static QueueHandle_t pid_cola_servo;
static volatile bool pid_fallo_servo;
static double pid_angulo_solicitado;

/* Mejoras del PID (docs/05_control.md §5.7). PID las reinicia a desactivadas. */
#define PID_HISTERESIS_REGIONES 0.05
#define PID_PERTURBACION_MAXIMA_DEG 20
#define PID_ANTIBLOQUEO_MUESTRAS_MAXIMAS 20
#define PID_ANTIBLOQUEO_LIBERACION_MAXIMA_MS 2000
static double pid_kp_alta, pid_ki_alta, pid_umbral_rpm;      /* PIDG; umbral 0 desactiva */
static int pid_region = -1;                                    /* -1 sin elegir, 0 baja, 1 alta */
static double pid_perturbacion_deg, pid_perturbacion_inicio_ms; /* PIDX; 0 grados desactiva */
static double pid_perturbacion_aplicada;
static double pid_antibloqueo_k, pid_antibloqueo_liberacion_ms; /* PIDA; k 0 desactiva */
static unsigned pid_antibloqueo_n;
static double pid_antibloqueo_omega[PID_ANTIBLOQUEO_MUESTRAS_MAXIMAS + 1];
static int64_t pid_antibloqueo_tiempo_us[PID_ANTIBLOQUEO_MUESTRAS_MAXIMAS + 1];
static unsigned pid_antibloqueo_cuenta, pid_antibloqueo_activaciones;
static bool pid_antibloqueo_activo;
static int64_t pid_antibloqueo_hasta_us = -1;

/* En ESP32 ledc_ll_set_duty_start espera activamente la trama PWM anterior.
 * Este unico trabajador de PID vive en CPU1: la adquisicion y la ISR optica,
 * instaladas en CPU0, no deben esperar esa actualizacion de 50 Hz. La cola
 * conserva solo la ultima orden, no reproduce ordenes atrasadas. */
static void actualizar_servo_pid(void *argumento)
{
    (void)argumento;
    double angulo;
    for (;;) {
        if (xQueueReceive(pid_cola_servo,&angulo,portMAX_DELAY)==pdTRUE &&
            servo_freno_ordenar(angulo)!=ESP_OK) pid_fallo_servo=true;
    }
}

static esp_err_t ordenar_servo(double angulo)
{
    if (!modo_pid || !pid_cola_servo) {
        esp_err_t resultado=servo_freno_ordenar(angulo);
        if (resultado==ESP_OK) pid_angulo_solicitado=angulo;
        return resultado;
    }
    uint32_t pulso;
    if (!freno_convertir_pulso(&montaje,angulo,&pulso)) return ESP_ERR_INVALID_ARG;
    if (pid_fallo_servo) return ESP_FAIL;
    if (xQueueOverwrite(pid_cola_servo,&angulo)!=pdPASS) return ESP_FAIL;
    pid_angulo_solicitado=angulo;
    return ESP_OK;
}

/* Exige una referencia nueva tras iniciar un ensayo o perder una lectura valida. */
static void reiniciar_estabilidad(void)
{
    velocidad_referencia_estabilidad_rpm = NAN;
    lecturas_estables = 0;
    ultima_lectura_estabilidad_us = -1;
    ultimo_pulso_estabilidad_us = -1;
}

/* Solicita una lectura a la tarea coordinadora, sin transmitir desde el callback. */
static void solicitar_muestra(void *argumento)
{
    (void)argumento;
    xTaskNotifyGive(tarea_aplicacion);
}

/* Devuelve errores estructurados que el receptor separa del CSV. */
static void informar_error(const char *motivo)
{
    if (!protocolo_emitir("# {\"tipo\":\"error\",\"motivo\":\"%s\",\"parametros\":{"
        "\"motor_maximo_porcentaje\":%d,\"motor_maximo_impulso_ms\":%d,"
        "\"servo_minimo_deg\":%d,\"servo_maximo_deg\":%d,\"servo_liberado_deg\":%d,"
        "\"estabilidad_tolerancia_porcentaje\":%.1f,\"estabilidad_lecturas\":%d,"
        "\"estabilidad_periodo_ms\":%d,\"espera_maxima_ms\":%d}}", motivo,
        montaje.motor_maximo_porcentaje, montaje.motor_maximo_impulso_ms,
        montaje.servo_minimo_deg, montaje.servo_maximo_deg, montaje.servo_liberado_deg,
        ESTABILIDAD_TOLERANCIA_RELATIVA * 100, ESTABILIDAD_LECTURAS_REQUERIDAS,
        ESTABILIDAD_PERIODO_LECTURA_US / 1000, ENSAYO_ESPERA_MAXIMA_MS) && registrando)
        cierre_correcto = false;
}

/* Publica todos los parametros efectivos sin truncar una unica linea demasiado grande. */
static bool informar_configuracion(void)
{
    bool correcto = protocolo_emitir("# {\"tipo\":\"configuracion\",\"grupo\":\"ensayo\","
        "\"periodo_ms\":%" PRIu32 ",\"duracion_ms\":%" PRIu32 ",\"timeout_ms\":%" PRIu32 ","
        "\"estabilidad_tolerancia_porcentaje\":%.1f,\"estabilidad_lecturas\":%d,"
        "\"estabilidad_periodo_ms\":%d}", ensayo.periodo_ms, ensayo.duracion_ms, ensayo.timeout_ms,
        ESTABILIDAD_TOLERANCIA_RELATIVA * 100, ESTABILIDAD_LECTURAS_REQUERIDAS,
        ESTABILIDAD_PERIODO_LECTURA_US / 1000);
    correcto &= protocolo_emitir("# {\"tipo\":\"configuracion\",\"grupo\":\"sensor\","
        "\"gpio\":%d,\"flanco_bajada\":%s,\"pulsos_por_vuelta\":%" PRIu32 ",\"ventana_pulsos\":%" PRIu32 ","
        "\"minimo_pulso_us\":%" PRIu32 "}", montaje.sensor_gpio, montaje.flanco_bajada ? "true" : "false",
        montaje.pulsos_por_vuelta, montaje.ventana_pulsos, montaje.intervalo_minimo_pulso_us);
    correcto &= protocolo_emitir("# {\"tipo\":\"configuracion\",\"grupo\":\"servo\","
        "\"gpio\":%d,\"frecuencia_hz\":%d,\"minimo_deg\":%d,\"maximo_deg\":%d,\"liberado_deg\":%d,"
        "\"pulso_minimo_us\":%d,\"pulso_maximo_us\":%d}", montaje.servo_gpio,
        montaje.servo_frecuencia_hz, montaje.servo_minimo_deg, montaje.servo_maximo_deg,
        montaje.servo_liberado_deg, montaje.servo_pulso_minimo_us, montaje.servo_pulso_maximo_us);
    correcto &= protocolo_emitir("# {\"tipo\":\"configuracion\",\"grupo\":\"motor\","
        "\"enable_gpio\":%d,\"entrada1_gpio\":%d,\"entrada2_gpio\":%d,\"frecuencia_hz\":%d,"
        "\"maximo_porcentaje\":%d,\"maximo_impulso_ms\":%d}", montaje.motor_enable_gpio,
        montaje.motor_entrada1_gpio, montaje.motor_entrada2_gpio, montaje.motor_frecuencia_hz,
        montaje.motor_maximo_porcentaje, montaje.motor_maximo_impulso_ms);
    if (modo_pid) correcto &= protocolo_emitir("# {\"tipo\":\"configuracion\",\"grupo\":\"pid\","
        "\"kp\":%.9g,\"ki\":%.9g,\"kd\":%.9g,\"tf_s\":%.6g,\"pendiente_rpm_s\":%.6g,"
        "\"minimo_deg\":%.6g,\"maximo_deg\":%.6g,\"unidades\":\"rad/s\",\"anti_windup\":true}",
        pid_kp,pid_ki,pid_kd,pid_tf_s,pid_pendiente_rpm_s,pid_min_deg,pid_max_deg);
    if (modo_pid) correcto &= protocolo_emitir("# {\"tipo\":\"configuracion\",\"grupo\":\"mejoras\","
        "\"regiones_kp\":%.9g,\"regiones_ki\":%.9g,\"regiones_umbral_rpm\":%.6g,\"regiones_histeresis\":%.3g,"
        "\"perturbacion_deg\":%.6g,\"perturbacion_inicio_ms\":%.6g,"
        "\"antibloqueo_k\":%.6g,\"antibloqueo_n\":%u,\"antibloqueo_liberacion_ms\":%.6g}",
        pid_kp_alta, pid_ki_alta, pid_umbral_rpm, PID_HISTERESIS_REGIONES, pid_perturbacion_deg,
        pid_perturbacion_inicio_ms, pid_antibloqueo_k, pid_antibloqueo_n, pid_antibloqueo_liberacion_ms);
    return correcto;
}

/* Guarda cambios aplicados con su tiempo ESP32, fuera de las tres columnas numericas. */
static bool informar_evento(const char *evento, double valor, int64_t tiempo_us)
{
    double tiempo_ms = registrando || cerrando ? (tiempo_us - reloj.inicio_us) / 1000.0 : -1.0;
    return protocolo_emitir("# {\"tipo\":\"evento\",\"evento\":\"%s\",\"tiempo_ms\":%.3f,\"valor\":%.3f}",
        evento, tiempo_ms, valor);
}

/* Expone la lectura y banda usadas en la decision, incluida la nueva referencia tras reiniciar. */
static void informar_estabilidad(const lectura_velocidad_t *lectura, double referencia_evaluada_rpm,
    const char *decision, int64_t tiempo_us)
{
    char velocidad[32] = "null", referencia[32] = "null", minimo[32] = "null", maximo[32] = "null";
    char referencia_siguiente[32] = "null";
    if (isfinite(lectura->velocidad_rpm))
        snprintf(velocidad, sizeof(velocidad), "%.3f", lectura->velocidad_rpm);
    if (isfinite(referencia_evaluada_rpm)) {
        snprintf(referencia, sizeof(referencia), "%.3f", referencia_evaluada_rpm);
        snprintf(minimo, sizeof(minimo), "%.3f", referencia_evaluada_rpm * (1 - ESTABILIDAD_TOLERANCIA_RELATIVA));
        snprintf(maximo, sizeof(maximo), "%.3f", referencia_evaluada_rpm * (1 + ESTABILIDAD_TOLERANCIA_RELATIVA));
    }
    if (isfinite(velocidad_referencia_estabilidad_rpm))
        snprintf(referencia_siguiente, sizeof(referencia_siguiente), "%.3f", velocidad_referencia_estabilidad_rpm);
    protocolo_emitir("# {\"tipo\":\"estabilidad\",\"tiempo_ms\":%.3f,\"velocidad_rpm\":%s,"
        "\"referencia_rpm\":%s,\"minimo_rpm\":%s,\"maximo_rpm\":%s,"
        "\"referencia_siguiente_rpm\":%s,\"lecturas\":%" PRIu32 ",\"requeridas\":%d,\"decision\":\"%s\"}",
        (tiempo_us - inicio_aceleracion_us) / 1000.0, velocidad, referencia, minimo, maximo,
        referencia_siguiente, lecturas_estables, ESTABILIDAD_LECTURAS_REQUERIDAS, decision);
    ultimo_diagnostico_estabilidad_us = tiempo_us;
}

/* Finaliza adquisicion antes de liberar; el cierre FIFO se reintenta si la cola estaba llena. */
static void terminar_registro(const char *motivo, bool correcto)
{
    if (!registrando) return;
    esp_timer_stop(temporizador);
    registrando = false;
    cerrando = true;
    tiempo_fin_us = esp_timer_get_time();
    int64_t limite_us = reloj.inicio_us + (int64_t)ensayo.duracion_ms * 1000;
    reloj_registro_cerrar(&reloj, tiempo_fin_us < limite_us ? tiempo_fin_us : limite_us, ensayo.periodo_ms);
    pulsos_rechazados_finales = sensor_optico_leer().pulsos_rechazados;
    motivo_cierre = motivo;
    cierre_correcto &= correcto;
    esp_err_t resultado_motor = motor_ordenar(0, tiempo_fin_us);
    esp_err_t resultado_servo = ordenar_servo(montaje.servo_liberado_deg);
    if (resultado_motor != ESP_OK || resultado_servo != ESP_OK) {
        cierre_correcto = false;
        motivo_cierre = "fallo_actuador";
    }
}

/* Cierra solo despues de los mensajes pendientes y declara transporte incompleto ante huecos. */
static void intentar_cierre(void)
{
    if (!cerrando) return;
    bool completo = cierre_correcto && !protocolo_fallo() &&
        muestras_enviadas == reloj.muestras_producidas && reloj.vencimientos_perdidos == 0;
    if (protocolo_emitir("# {\"tipo\":\"fin\",\"ensayo\":%" PRIu32 ",\"motivo\":\"%s\",\"completo\":%s,"
        "\"producidas\":%" PRIu32 ",\"enviadas\":%" PRIu32 ",\"vencimientos_perdidos\":%" PRIu32 ","
        "\"pulsos_rechazados\":%" PRIu32 ",\"dt_min_us\":%" PRId64 ",\"dt_max_us\":%" PRId64 ","
        "\"tiempo_fin_ms\":%.3f,\"liberado_deg\":%d}", numero_ensayo, motivo_cierre,
        completo ? "true" : "false", reloj.muestras_producidas, muestras_enviadas,
        reloj.vencimientos_perdidos, pulsos_rechazados_finales - pulsos_rechazados_iniciales,
        reloj.intervalo_minimo_us, reloj.intervalo_maximo_us,
        (tiempo_fin_us - reloj.inicio_us) / 1000.0, montaje.servo_liberado_deg)) cerrando = false;
}

/* Inversa de la curva identificada. u=0 libera; por debajo de la primera fuerza
 * medida se usa el primer angulo activo, sin inventar una calibracion intermedia. */
static double pid_angulo(double u)
{
    if (u <= 0) return montaje.servo_liberado_deg;
    for (unsigned j=0; j<pid_puntos; ++j) {
        if (u <= pid_fracciones[j]) {
            if (j==0) return pid_angulos[0];
            double proporcion=(u-pid_fracciones[j-1])/(pid_fracciones[j]-pid_fracciones[j-1]);
            return pid_angulos[j-1]+proporcion*(pid_angulos[j]-pid_angulos[j-1]);
        }
    }
    return pid_max_deg;
}

/* Fraccion de Dmax que da un angulo, con la misma tabla de la inversa; 0 antes del contacto. */
static double pid_fraccion(double angulo)
{
    if (pid_puntos == 0 || angulo < pid_angulos[0]) return 0;
    for (unsigned j = 1; j < pid_puntos; ++j) {
        if (angulo <= pid_angulos[j]) {
            double proporcion = (angulo - pid_angulos[j - 1]) / (pid_angulos[j] - pid_angulos[j - 1]);
            return pid_fracciones[j - 1] + proporcion * (pid_fracciones[j] - pid_fracciones[j - 1]);
        }
    }
    return pid_fracciones[pid_puntos - 1];
}

/* Regiones de operacion: ganancias segun la velocidad, con histeresis para no
 * conmutar por cada fluctuacion. El integral se conserva en unidades de u;
 * cambiar Kp si puede provocar un salto en la parte proporcional del mando. */
static void actualizar_region(double rpm)
{
    if (pid_umbral_rpm <= 0) return;
    double histeresis = PID_HISTERESIS_REGIONES * pid_umbral_rpm;
    if (pid_region < 0) pid_region = rpm >= pid_umbral_rpm;
    else if (pid_region == 1 && rpm < pid_umbral_rpm - histeresis) pid_region = 0;
    else if (pid_region == 0 && rpm >= pid_umbral_rpm + histeresis) pid_region = 1;
    controlador.kp = pid_region ? pid_kp_alta : pid_kp;
    controlador.ki = pid_region ? pid_ki_alta : pid_ki;
}

/* Antibloqueo simplificado: con las ultimas n+1 velocidades validas estima la desaceleracion y
 * libera el freno si supera la que explican la friccion y el freno ordenado, mas el margen de
 * ruido k*omega (k en 1/s). Usa el tiempo real de la ventana y la ultima orden,
 * no una posicion medida del servo. Un disparo puede ser ruido o error de modelo:
 * no identifica bloqueo fisico ni deslizamiento vehicular. Devuelve true durante
 * la liberacion; el llamador omite el paso PID y deja el integral congelado. */
static bool antibloqueo_libera(int64_t ahora, double omega)
{
    if (pid_antibloqueo_k <= 0) return false;
    if (pid_antibloqueo_activo) {
        if (ahora < pid_antibloqueo_hasta_us) return true;
        pid_antibloqueo_activo = false;
        pid_antibloqueo_cuenta = 0;  /* exige n+1 lecturas nuevas antes de evaluar otra vez */
    }
    if (pid_antibloqueo_cuenta == pid_antibloqueo_n + 1) {
        for (unsigned j = 1; j <= pid_antibloqueo_n; ++j) {
            pid_antibloqueo_omega[j - 1] = pid_antibloqueo_omega[j];
            pid_antibloqueo_tiempo_us[j - 1] = pid_antibloqueo_tiempo_us[j];
        }
        --pid_antibloqueo_cuenta;
    }
    pid_antibloqueo_omega[pid_antibloqueo_cuenta] = omega;
    pid_antibloqueo_tiempo_us[pid_antibloqueo_cuenta++] = ahora;
    if (pid_antibloqueo_cuenta < pid_antibloqueo_n + 1) return false;
    double desaceleracion = (pid_antibloqueo_omega[0] - omega) / ((ahora - pid_antibloqueo_tiempo_us[0]) / 1e6);
    double limite = pid_c + pid_b * omega + pid_fraccion(pid_angulo_solicitado) * pid_dmax +
        pid_antibloqueo_k * omega;
    if (desaceleracion <= limite) return false;
    pid_antibloqueo_activo = true;
    pid_antibloqueo_hasta_us = ahora + (int64_t)(pid_antibloqueo_liberacion_ms * 1000);
    pid_antibloqueo_cuenta = 0;
    ++pid_antibloqueo_activaciones;
    return true;
}

/* Libera el freno sin integrar: sin pulsos, lectura invalida o antibloqueo. */
static bool liberar_freno_pid(void)
{
    pid_u = 0;
    pid_perturbacion_aplicada = 0;
    if (ordenar_servo(montaje.servo_liberado_deg) != ESP_OK) {
        terminar_registro("fallo_actuador", false);
        return false;
    }
    return true;
}

/* Un paso por muestra registrada: primero plazos y validez, despues referencia,
 * mejoras y mando. NaN, cero por timeout y liberacion antibloqueo son estados
 * distintos; ninguno debe alimentar el integrador como una medida valida. */
static bool controlar_pid(const lectura_velocidad_t *lectura)
{
    int64_t ahora = lectura->tiempo_lectura_us;
    if (pid_ultima_us >= 0 && ahora - pid_ultima_us > (int64_t)ensayo.periodo_ms * 2000) {
        terminar_registro("pid_plazo_perdido", false);
        return false;
    }
    pid_ultima_us = ahora;
    if (lectura->estado == VELOCIDAD_SIN_PULSOS) {
        /* Un cero por timeout no es una lectura invalida: termina ese intervalo. */
        pid_invalida_us = -1;
        pid_antibloqueo_cuenta = 0;
        if (!liberar_freno_pid()) return false;
        if (pid_cero_us < 0) pid_cero_us = ahora;
        if (ahora - pid_cero_us >= 1000000) pid_fin_pendiente = true;
        pid_referencia_rpm = pid_inicio_us < 0 ? 0 :
            fmax(0, pid_w0_rpm - pid_pendiente_rpm_s * (ahora - pid_inicio_us) / 1e6);
        pid_error_rpm = -pid_referencia_rpm;
        return true;
    }
    if (lectura->estado != VELOCIDAD_VALIDA || !isfinite(lectura->velocidad_rpm)) {
        /* El segundo de parada debe ser continuo, sin NaN intermedios. */
        pid_cero_us = -1;
        pid_antibloqueo_cuenta = 0;
        if (pid_invalida_us < 0) pid_invalida_us = ahora;
        if (ahora - pid_invalida_us > (int64_t)ensayo.timeout_ms * 2000) {
            terminar_registro("pid_sensor_invalido", false);
            return false;
        }
        /* No integra informacion ausente; libera mientras espera pulsos nuevos. */
        if (!liberar_freno_pid()) return false;
        pid_error_rpm = NAN;
        return true;
    }
    pid_invalida_us = pid_cero_us = -1;
    double rpm = lectura->velocidad_rpm;
    /* Los tiempos del CSV parten del corte del motor. La rampa tiene otro origen:
     * la primera lectura valida tras la espera de caida libre (normalmente 300 ms). */
    if (ahora - reloj.inicio_us < (int64_t)espera_freno_ms * 1000) {
        pid_referencia_rpm = rpm;
        pid_error_rpm = pid_u = 0;
        return true;
    }
    if (pid_inicio_us < 0) {
        double pendiente = pid_pendiente_rpm_s * RPM_A_RAD_S;
        /* El freno solo quita energia: la rampa no puede ser menor que la caida
         * libre inicial ni exigir mas que el freno maximo al acercarse a cero. */
        if (pendiente < pid_c + pid_b * rpm * RPM_A_RAD_S || pendiente > pid_c + pid_dmax) {
            terminar_registro("pid_rampa_no_alcanzable", false);
            return false;
        }
        pid_inicio_us = ahora;
        pid_w0_rpm = rpm;
        pid_reiniciar(&controlador);
    }
    pid_referencia_rpm = fmax(0, pid_w0_rpm - pid_pendiente_rpm_s * (ahora - pid_inicio_us) / 1e6);
    pid_error_rpm = rpm - pid_referencia_rpm;
    double omega = rpm * RPM_A_RAD_S;
    actualizar_region(rpm);
    if (antibloqueo_libera(ahora, omega)) return liberar_freno_pid();
    /* Anticipacion: alpha = c + b*omega + Dmax*u. El PI corrige el error de ese
     * balance; la inversa estatica traduce u al angulo que puede producirlo. */
    double base = fmax(0, fmin(1, (pid_pendiente_rpm_s * RPM_A_RAD_S - pid_c - pid_b * omega) / pid_dmax));
    pid_u = pid_paso_con_base(&controlador, pid_referencia_rpm * RPM_A_RAD_S, omega, base);
    double angulo = pid_angulo(pid_u);
    pid_perturbacion_aplicada = 0;
    /* Offset experimental posterior al PID y su inversa, solo con freno aplicado.
     * El PID observa su efecto en RPM; no recibe una compensacion directa del
     * offset. Esto ensaya una perturbacion del actuador, no una fuerza externa medida. */
    if (pid_perturbacion_deg != 0 && pid_u > 0 &&
        ahora - pid_inicio_us >= (int64_t)(pid_perturbacion_inicio_ms * 1000)) {
        double perturbado = fmin(montaje.servo_maximo_deg,
            fmax(montaje.servo_minimo_deg, angulo + pid_perturbacion_deg));
        pid_perturbacion_aplicada = perturbado - angulo;
        angulo = perturbado;
    }
    if (ordenar_servo(angulo) != ESP_OK) {
        terminar_registro("fallo_actuador", false);
        return false;
    }
    return true;
}

/* Toma una instantanea real; si hubo un retraso no repite muestras para cubrirlo. */
static void adquirir_muestra(void)
{
    lectura_velocidad_t lectura = sensor_optico_leer();
    if (!reloj_registro_muestrear(&reloj, lectura.tiempo_lectura_us, ensayo.periodo_ms)) return;
    if (modo_pid && pid_fallo_servo) { terminar_registro("fallo_actuador",false); return; }
    if (modo_pid && !controlar_pid(&lectura)) return;
    if (lectura.estado != estado_sensor_anterior) {
        if (!informar_evento("estado_sensor", lectura.estado, lectura.tiempo_lectura_us)) {
            terminar_registro("cola_llena", false);
            return;
        }
        estado_sensor_anterior = lectura.estado;
    }
    bool enviada;
    if (modo_pid) enviada = protocolo_emitir("%.3f,%.3f,%.3f,%.3f,%.3f,%.6f,%d,%d,%.3f,%d",
        (lectura.tiempo_lectura_us - reloj.inicio_us) / 1000.0, pid_angulo_solicitado, lectura.velocidad_rpm,
        pid_referencia_rpm, pid_error_rpm, pid_u, controlador.saturado ? 1 : 0, pid_region > 0 ? 1 : 0,
        pid_perturbacion_aplicada, pid_antibloqueo_activo ? 1 : 0);
    else enviada=protocolo_emitir("%.3f,%.3f,%.3f", (lectura.tiempo_lectura_us - reloj.inicio_us) / 1000.0,
        servo_freno_angulo(), lectura.velocidad_rpm);
    if (!enviada) {
        terminar_registro("cola_llena", false);
        return;
    }
    ++muestras_enviadas;
    if (modo_pid && pid_fin_pendiente) terminar_registro("disco_detenido",true);
}

/* Exige calibracion, parametros y velocidad recientes antes de cortar el motor. */
static void iniciar_registro(void)
{
    if (!hardware_listo) { informar_error(motivo_hardware); return; }
    if (registrando || cerrando) { informar_error("ensayo_activo"); return; }
    if (!ensayo.periodo_ms) { informar_error("falta_CONFIG"); return; }
    if (protocolo_fallo()) { informar_error("fallo_uart_reiniciar"); return; }
    if (!servo_freno_liberado()) { informar_error("ordenar_freno_liberado"); return; }
    lectura_velocidad_t lectura = sensor_optico_leer();
    if (lectura.estado != VELOCIDAD_VALIDA) { informar_error("velocidad_no_disponible"); return; }
    if (protocolo_espacios() < 10) { informar_error("transmision_ocupada"); return; }
    if (motor_ordenar(0, esp_timer_get_time()) != ESP_OK) { informar_error("fallo_corte_motor"); return; }
    reloj_registro_iniciar(&reloj, esp_timer_get_time());
    registrando = true;
    if (modo_pid) {
        pid_inicio_us=pid_ultima_us=pid_cero_us=pid_invalida_us=-1;
        pid_fin_pendiente=false;
        pid_angulo_solicitado=montaje.servo_liberado_deg;
        pid_referencia_rpm=lectura.velocidad_rpm; pid_error_rpm=pid_u=0;
        pid_iniciar(&controlador,pid_kp,pid_ki,pid_kd,ensayo.periodo_ms/1000.0,pid_tf_s,0,1,true);
        pid_region = -1;
        pid_perturbacion_aplicada = 0;
        pid_antibloqueo_cuenta = pid_antibloqueo_activaciones = 0;
        pid_antibloqueo_activo = false;
        pid_antibloqueo_hasta_us = -1;
    }
    cierre_correcto = true;
    muestras_enviadas = 0;
    ++numero_ensayo;
    pulsos_rechazados_iniciales = lectura.pulsos_rechazados;
    estado_sensor_anterior = lectura.estado;
    ulTaskNotifyTake(pdTRUE, 0);
    protocolo_emitir("# {\"tipo\":\"inicio\",\"protocolo\":1,\"ensayo\":%" PRIu32 ","
        "\"firmware\":\"%s\",\"corte_motor_us\":%" PRId64 "}", numero_ensayo,
        esp_app_get_description()->version, reloj.inicio_us);
    const char *cabecera = modo_pid ? "tiempo_ms,freno_deg,velocidad_rpm,referencia_rpm,error_rpm,"
        "control_norm,saturado,region,perturbacion_deg,antibloqueo" : "tiempo_ms,freno_deg,velocidad_rpm";
    if (!informar_configuracion() || !protocolo_emitir("%s",cabecera)) {
        terminar_registro("cola_llena", false);
        return;
    }
    if (esp_timer_start_periodic(temporizador, (uint64_t)ensayo.periodo_ms * 1000) != ESP_OK) {
        terminar_registro("fallo_temporizador", false);
        return;
    }
    adquirir_muestra();
}

/* Valida ENSAYO completo antes de mover nada y arranca la aceleracion vigilada. */
static void iniciar_ensayo_automatico(const comando_t *comando)
{
    double porcentaje = comando->valores[0], angulo = comando->valores[1], espera = comando->valores[2];
    uint32_t pulso_us;
    if (!hardware_listo) { informar_error(motivo_hardware); return; }
    if (registrando || acelerando) { informar_error("ensayo_activo"); return; }
    if (!ensayo.periodo_ms) { informar_error("falta_CONFIG"); return; }
    if (!servo_freno_liberado()) { informar_error("ordenar_freno_liberado"); return; }
    if (espera < 0 || espera > ENSAYO_ESPERA_MAXIMA_MS || floor(espera) != espera ||
        !freno_convertir_pulso(&montaje, angulo, &pulso_us)) {
        informar_error("parametros_ENSAYO_invalidos"); return;
    }
    int64_t ahora = esp_timer_get_time();
    if (porcentaje <= 0 || motor_ordenar(porcentaje, ahora) != ESP_OK) { informar_error("mando_rechazado"); return; }
    acelerando = true;
    freno_pendiente = false;
    freno_automatico_deg = angulo;
    espera_freno_ms = (uint32_t)espera;
    reiniciar_estabilidad();
    inicio_aceleracion_us = ahora;
    ultimo_diagnostico_estabilidad_us = -1;
    informar_evento("motor", porcentaje, ahora);
}

/* Cuenta cinco lecturas nuevas, separadas 500 ms, dentro de una banda fija de +/-7 %.
 * Esta cadencia decide cuando cortar el motor; no es el Ts del registro/PID.
 * Exigir un pulso mas reciente evita contar otra vez la misma ventana retenida.
 * Salir por arriba o abajo reinicia la referencia y cuenta esa lectura como 1/5. */
static void vigilar_ensayo_automatico(int64_t tiempo_us)
{
    if (acelerando) {
        if (motor_porcentaje() <= 0) {  /* limite de impulso, STOP o MOTOR 0 */
            acelerando = false;
            informar_error("velocidad_maxima_no_alcanzada");
            return;
        }
        lectura_velocidad_t lectura = sensor_optico_leer();
        if (lectura.estado != VELOCIDAD_VALIDA || !isfinite(lectura.velocidad_rpm) ||
            lectura.velocidad_rpm <= 0) {
            double referencia_anterior_rpm = velocidad_referencia_estabilidad_rpm;
            bool reinicia_conteo = lecturas_estables > 0;
            velocidad_referencia_estabilidad_rpm = NAN;
            lecturas_estables = 0;
            /* Conserva la cadencia aun si alternan lecturas validas e invalidas. */
            if (reinicia_conteo || ultimo_diagnostico_estabilidad_us < 0 ||
                tiempo_us - ultimo_diagnostico_estabilidad_us >= ESTABILIDAD_PERIODO_LECTURA_US)
                informar_estabilidad(&lectura, referencia_anterior_rpm, "invalida", tiempo_us);
            return;
        }
        if (lectura.ultimo_pulso_us <= ultimo_pulso_estabilidad_us ||
            (ultima_lectura_estabilidad_us >= 0 &&
             tiempo_us - ultima_lectura_estabilidad_us < ESTABILIDAD_PERIODO_LECTURA_US)) return;
        ultima_lectura_estabilidad_us = tiempo_us;
        ultimo_pulso_estabilidad_us = lectura.ultimo_pulso_us;
        double referencia_evaluada_rpm = velocidad_referencia_estabilidad_rpm;
        const char *decision;
        if (!isfinite(velocidad_referencia_estabilidad_rpm) ||
            fabs(lectura.velocidad_rpm - velocidad_referencia_estabilidad_rpm) >
                velocidad_referencia_estabilidad_rpm * ESTABILIDAD_TOLERANCIA_RELATIVA) {
            decision = isfinite(velocidad_referencia_estabilidad_rpm) ? "fuera" : "referencia";
            if (!isfinite(referencia_evaluada_rpm)) referencia_evaluada_rpm = lectura.velocidad_rpm;
            velocidad_referencia_estabilidad_rpm = lectura.velocidad_rpm;
            lecturas_estables = 1;
        } else {
            ++lecturas_estables;
            decision = lecturas_estables >= ESTABILIDAD_LECTURAS_REQUERIDAS ? "aceptada" : "dentro";
        }
        informar_estabilidad(&lectura, referencia_evaluada_rpm, decision, tiempo_us);
        if (lecturas_estables >= ESTABILIDAD_LECTURAS_REQUERIDAS) {
            acelerando = false;
            informar_evento("velocidad_maxima", velocidad_referencia_estabilidad_rpm, tiempo_us);
            iniciar_registro();
            freno_pendiente = registrando && !modo_pid;
        }
        return;
    }
    if (freno_pendiente && !registrando) freno_pendiente = false;
    if (freno_pendiente && tiempo_us - reloj.inicio_us >= (int64_t)espera_freno_ms * 1000) {
        freno_pendiente = false;
        if (ordenar_servo(freno_automatico_deg) != ESP_OK) {
            informar_error("mando_rechazado");
            terminar_registro("fallo_actuador", false);
            return;
        }
        if (!informar_evento("freno", freno_automatico_deg, tiempo_us)) terminar_registro("cola_llena", false);
    }
}

/* Consulta estado sin enviar NaN como un numero JSON invalido. */
static void informar_estado(void)
{
    char angulo[32] = "null", velocidad[32] = "null";
    if (isfinite(servo_freno_angulo())) snprintf(angulo, sizeof(angulo), "%.3f", servo_freno_angulo());
    lectura_velocidad_t lectura = sensor_optico_leer();
    if (hardware_listo && isfinite(lectura.velocidad_rpm))
        snprintf(velocidad, sizeof(velocidad), "%.1f", lectura.velocidad_rpm);
    protocolo_emitir("# {\"tipo\":\"estado\",\"hardware_listo\":%s,\"motivo\":\"%s\","
        "\"registrando\":%s,\"acelerando\":%s,\"motor_porcentaje\":%.3f,\"freno_deg\":%s,"
        "\"velocidad_rpm\":%s}", hardware_listo ? "true" : "false", motivo_hardware,
        registrando ? "true" : "false", acelerando ? "true" : "false", motor_porcentaje(), angulo, velocidad);
}

/* Procesa ordenes completas; CONFIG y reactivacion de motor quedan bloqueados en captura. */
static void ejecutar_comando(const char *linea)
{
    comando_t comando = comando_interpretar(linea);
    if (comando.tipo == COMANDO_STATUS) { informar_estado(); return; }
    if (comando.tipo == COMANDO_STOP) {
        acelerando = freno_pendiente = false;
        if (registrando) terminar_registro("STOP", true);
        else if (!cerrando) {
            if (hardware_listo) {
                esp_err_t resultado_motor = motor_ordenar(0, esp_timer_get_time());
                esp_err_t resultado_servo = ordenar_servo(montaje.servo_liberado_deg);
                if (resultado_motor != ESP_OK || resultado_servo != ESP_OK) {
                    informar_error("fallo_actuador"); return;
                }
            }
            protocolo_emitir("# {\"tipo\":\"ok\",\"comando\":\"STOP\"}");
        }
        return;
    }
    if (cerrando) { informar_error("cierre_pendiente"); return; }
    if (comando.tipo == COMANDO_CONFIG_CONSULTA) {
        if (!registrando) informar_configuracion();
        else informar_error("ensayo_activo");
        return;
    }
    if (comando.tipo == COMANDO_CONFIG) {
        configuracion_ensayo_t nueva_configuracion;
        if (registrando || motor_porcentaje() > 0) { informar_error("CONFIG_requiere_reposo"); return; }
        if (!comando_configuracion(&comando, montaje.intervalo_minimo_pulso_us, &nueva_configuracion)) {
            informar_error("tiempos_CONFIG_invalidos"); return;
        }
        ensayo = nueva_configuracion;
        sensor_optico_configurar_timeout((int64_t)ensayo.timeout_ms * 1000);
        protocolo_emitir("# {\"tipo\":\"ok\",\"comando\":\"CONFIG\",\"periodo_ms\":%" PRIu32
            ",\"duracion_ms\":%" PRIu32 ",\"timeout_ms\":%" PRIu32 "}",
            ensayo.periodo_ms, ensayo.duracion_ms, ensayo.timeout_ms);
        return;
    }
    if (comando.tipo >= COMANDO_PID && comando.tipo <= COMANDO_PIDA) {
        if (registrando || acelerando || motor_porcentaje()>0) { informar_error("PID_requiere_reposo"); return; }
        double a=comando.valores[0],b=comando.valores[1],c=comando.valores[2];
        bool valido=false;
        if (comando.tipo==COMANDO_PID && a>=0 && b>=0 && c>=0 && a+b+c>0) {
            pid_kp=a; pid_ki=b; pid_kd=c; pid_puntos=0;
            pid_ganancias_listas=true; pid_modelo_listo=pid_rampa_lista=false; valido=true;
            pid_umbral_rpm = pid_perturbacion_deg = pid_antibloqueo_k = 0;
        } else if (comando.tipo==COMANDO_PIDM && a>=0 && b>=0 && c>0) {
            pid_c=a; pid_b=b; pid_dmax=c; pid_modelo_listo=true; valido=true;
        } else if (comando.tipo==COMANDO_PIDR && a>0 && b<c && b>=montaje.servo_minimo_deg &&
                   c<=montaje.servo_maximo_deg && b>montaje.servo_liberado_deg) {
            pid_pendiente_rpm_s=a; pid_min_deg=b; pid_max_deg=c; pid_puntos=0; pid_rampa_lista=true; valido=true;
        } else if (comando.tipo==COMANDO_PIDF && a>0 && a<=10000) {
            pid_tf_s=a/1000; valido=true;
        } else if (comando.tipo==COMANDO_PIDP && pid_rampa_lista && pid_puntos<PID_PUNTOS_MAXIMOS &&
                   a>=pid_min_deg && a<=pid_max_deg && b>0 && b<=1 &&
                   (!pid_puntos || (a>pid_angulos[pid_puntos-1] && b>pid_fracciones[pid_puntos-1]))) {
            pid_angulos[pid_puntos]=a; pid_fracciones[pid_puntos++]=b; valido=true;
        } else if (comando.tipo == COMANDO_PIDG && pid_ganancias_listas && a >= 0 && b >= 0 && c >= 0) {
            pid_kp_alta = a; pid_ki_alta = b; pid_umbral_rpm = c; valido = true;
        } else if (comando.tipo == COMANDO_PIDX && pid_ganancias_listas &&
                   fabs(a) <= PID_PERTURBACION_MAXIMA_DEG && b >= 0 && b <= 60000) {
            pid_perturbacion_deg = a; pid_perturbacion_inicio_ms = b; valido = true;
        } else if (comando.tipo == COMANDO_PIDA && pid_ganancias_listas && a >= 0 && b >= 1 &&
                   b <= PID_ANTIBLOQUEO_MUESTRAS_MAXIMAS && floor(b) == b &&
                   c > 0 && c <= PID_ANTIBLOQUEO_LIBERACION_MAXIMA_MS) {
            pid_antibloqueo_k = a; pid_antibloqueo_n = (unsigned)b; pid_antibloqueo_liberacion_ms = c;
            valido = true;
        }
        if (!valido) informar_error("parametros_PID_invalidos");
        else protocolo_emitir("# {\"tipo\":\"ok\",\"comando\":\"PID_CONFIG\"}");
        return;
    }
    if (comando.tipo==COMANDO_ENSAYOPID) {
        if (registrando || acelerando) { informar_error("ensayo_activo"); return; }
        if (!pid_ganancias_listas || !pid_modelo_listo || !pid_rampa_lista || pid_puntos<2 ||
            fabs(pid_fracciones[pid_puntos-1]-1)>1e-6 || fabs(pid_angulos[pid_puntos-1]-pid_max_deg)>1e-6 ||
            ensayo.periodo_ms<10 || ensayo.periodo_ms>100) { informar_error("falta_configuracion_PID"); return; }
        comando_t inicio={.tipo=COMANDO_ENSAYO,.valores={comando.valores[0],montaje.servo_liberado_deg,comando.valores[1]}};
        modo_pid=true; iniciar_ensayo_automatico(&inicio);
        if (!acelerando) modo_pid=false;
        return;
    }
    if (comando.tipo == COMANDO_ENSAYO) {
        if (registrando || acelerando) { informar_error("ensayo_activo"); return; }
        modo_pid=false; iniciar_ensayo_automatico(&comando); return;
    }
    if (comando.tipo != COMANDO_MOTOR && comando.tipo != COMANDO_FRENO) {
        informar_error("comando_invalido"); return;
    }
    if (!hardware_listo) { informar_error(motivo_hardware); return; }
    esp_err_t resultado;
    if (comando.tipo == COMANDO_MOTOR) {
        if (comando.valores[0] > 0 && (registrando || !ensayo.periodo_ms || !servo_freno_liberado())) {
            informar_error("motor_requiere_reposo_CONFIG_y_liberacion"); return;
        }
        resultado = motor_ordenar(comando.valores[0], esp_timer_get_time());
    } else {
        if (modo_pid && registrando) { informar_error("ensayo_activo"); return; }
        if (motor_porcentaje() > 0) { informar_error("cortar_motor_antes_de_frenar"); return; }
        resultado = ordenar_servo(comando.valores[0]);
    }
    if (resultado != ESP_OK) {
        informar_error("mando_rechazado");
        if (registrando && resultado != ESP_ERR_INVALID_ARG) terminar_registro("fallo_actuador", false);
        return;
    }
    if (!informar_evento(comando.tipo == COMANDO_MOTOR ? "motor" : "freno",
        comando.valores[0], esp_timer_get_time()) && registrando) terminar_registro("cola_llena", false);
}

/* Inicializa hardware solo tras validar todos los GPIO y parametros fisicos. */
static void preparar_hardware(void)
{
    montaje = hardware_cargar();
    motivo_hardware = hardware_validar(&montaje);
    if (motivo_hardware) return;
    esp_err_t resultado = motor_iniciar(&montaje);
    if (resultado == ESP_OK) resultado = servo_freno_iniciar(&montaje);
    /* ledc_set_duty_and_update (servo y motor) exige el servicio de fades, y su
     * instalacion requiere LEDC ya configurado: va despues de ambos iniciar. */
    if (resultado == ESP_OK) resultado = ledc_fade_func_install(0);
    if (resultado == ESP_OK) resultado = sensor_optico_iniciar(&montaje);
    hardware_listo = resultado == ESP_OK;
    motivo_hardware = hardware_listo ? "listo" : "fallo_inicializacion";
}

/* Coordina serial y muestras notificadas; mantiene el motor vigilado aun sin PC. */
void app_main(void)
{
    if (protocolo_iniciar() != ESP_OK) return;
    tarea_aplicacion = xTaskGetCurrentTaskHandle();
    vTaskPrioritySet(NULL, 4);
    preparar_hardware();
    if (hardware_listo) {
        pid_cola_servo=xQueueCreate(1,sizeof(double));
        if (!pid_cola_servo || xTaskCreatePinnedToCore(actualizar_servo_pid,"servo_pid",3072,NULL,2,NULL,1)!=pdPASS) {
            hardware_listo=false; motivo_hardware="fallo_tarea_servo";
        }
    }
    esp_timer_create_args_t argumentos = {.callback = solicitar_muestra, .name = "asm2_registro"};
    if (esp_timer_create(&argumentos, &temporizador) != ESP_OK) {
        hardware_listo = false;
        motivo_hardware = "fallo_temporizador";
    }
    protocolo_emitir("# {\"tipo\":\"listo\",\"protocolo\":1,\"firmware\":\"%s\"}",
        esp_app_get_description()->version);
    informar_estado();
    for (;;) {
        int64_t tiempo_us = esp_timer_get_time();
        if (motor_vigilar(tiempo_us)) informar_evento("limite_impulso_motor", 0, tiempo_us);
        vigilar_ensayo_automatico(tiempo_us);
        if (protocolo_fallo() && motor_porcentaje() > 0) motor_ordenar(0, tiempo_us);
        if (registrando && protocolo_fallo()) terminar_registro("fallo_uart", false);
        if (registrando && tiempo_us - reloj.inicio_us >= (int64_t)ensayo.duracion_ms * 1000)
            terminar_registro("duracion", true);
        /* Varias notificaciones atrasadas se atienden con una sola lectura actual;
         * reloj_registro cuenta los plazos perdidos. No se inventan muestras pasadas. */
        if (ulTaskNotifyTake(pdTRUE, 0) && registrando) adquirir_muestra();
        intentar_cierre();
        char linea[COMANDO_LONGITUD_MAXIMA];
        int recibida = protocolo_recibir(linea, sizeof(linea));
        if (recibida == 1) ejecutar_comando(linea);
        else if (recibida < 0) informar_error("linea_descartada");
        vTaskDelay(pdMS_TO_TICKS(1));
    }
}
