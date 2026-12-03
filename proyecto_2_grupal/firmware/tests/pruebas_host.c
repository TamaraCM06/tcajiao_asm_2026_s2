/* Ejecuta codigo de produccion con fronteras SDK simuladas; no acredita hardware. */
#include <assert.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include "conversion_freno.h"
#include "../src/aplicacion.c"

static int64_t tiempo_virtual_us;
static double angulo_virtual;
static double motor_virtual;
static bool falla_motor;
static unsigned ordenes_motor;
static unsigned ordenes_servo;
static unsigned cantidad_mensajes;
static unsigned limite_mensajes;
static char mensajes[256][512];
static lectura_velocidad_t velocidad_virtual;
static bool congelar_pulso_virtual;

/* Devuelve tiempo virtual controlado por cada escenario. */
int64_t esp_timer_get_time(void) { return tiempo_virtual_us; }
/* Simula parada del temporizador sin planificar tareas. */
esp_err_t esp_timer_stop(esp_timer_handle_t identificador) { (void)identificador; return ESP_OK; }
/* Simula temporizador correcto sin producir muestras por si mismo. */
esp_err_t esp_timer_start_periodic(esp_timer_handle_t identificador, uint64_t periodo)
{ (void)identificador; assert(periodo > 0); return ESP_OK; }
/* Permite enlazar el punto de entrada sin ejecutarlo en los escenarios. */
esp_err_t esp_timer_create(const esp_timer_create_args_t *argumentos, esp_timer_handle_t *identificador)
{ (void)argumentos; *identificador = NULL; return ESP_OK; }
/* Etiqueta explicitamente la trama como simulada. */
const esp_app_desc_t *esp_app_get_description(void)
{ static const esp_app_desc_t descriptor = {.version = "simulacion_host"}; return &descriptor; }
/* Sustituye notificaciones; los escenarios llaman la adquisicion explicitamente. */
void xTaskNotifyGive(TaskHandle_t tarea) { (void)tarea; }
/* Sustituye notificaciones para poder enlazar el coordinador original. */
uint32_t ulTaskNotifyTake(int limpiar, uint32_t espera) { (void)limpiar; (void)espera; return 0; }
/* Sustituye identificacion de tareas. */
TaskHandle_t xTaskGetCurrentTaskHandle(void) { return NULL; }
/* Sustituye prioridades del RTOS. */
void vTaskPrioritySet(TaskHandle_t tarea, unsigned prioridad) { (void)tarea; (void)prioridad; }
/* Sustituye esperas del RTOS. */
void vTaskDelay(unsigned tiempo) { (void)tiempo; }
int xTaskCreatePinnedToCore(void (*funcion)(void *), const char *nombre, unsigned pila,
    void *argumento, unsigned prioridad, TaskHandle_t *tarea, int nucleo)
{ (void)funcion; (void)nombre; (void)pila; (void)argumento; (void)prioridad; (void)tarea; (void)nucleo; return pdPASS; }
QueueHandle_t xQueueCreate(unsigned longitud, size_t tamano)
{ (void)longitud; (void)tamano; return NULL; }
int xQueueReceive(QueueHandle_t cola, void *valor, uint32_t espera)
{ (void)cola; (void)valor; (void)espera; return 0; }
int xQueueOverwrite(QueueHandle_t cola, const void *valor)
{ (void)cola; (void)valor; return pdPASS; }
/* Sustituye instalacion serial. */
esp_err_t protocolo_iniciar(void) { return ESP_OK; }
/* Captura las mismas lineas que formatea la aplicacion de produccion. */
bool protocolo_emitir(const char *formato, ...)
{
    if (cantidad_mensajes >= limite_mensajes) return false;
    va_list argumentos;
    va_start(argumentos, formato);
    int longitud = vsnprintf(mensajes[cantidad_mensajes], 512, formato, argumentos);
    va_end(argumentos);
    assert(longitud > 0 && longitud < 511);
    ++cantidad_mensajes;
    return true;
}
/* Los escenarios inyectan comandos completos, sin emular bytes UART. */
int protocolo_recibir(char *linea, size_t capacidad) { (void)linea; (void)capacidad; return 0; }
/* Mantiene reserva suficiente para inicio; el fallo se inyecta al emitir. */
unsigned protocolo_espacios(void) { return 64; }
/* No simula errores electricos UART. */
bool protocolo_fallo(void) { return false; }
/* Sustituye inicializacion de sensor. */
esp_err_t sensor_optico_iniciar(const configuracion_hardware_t *parametros) { (void)parametros; return ESP_OK; }
/* Sustituye configuracion temporal del sensor. */
void sensor_optico_configurar_timeout(int64_t timeout_us) { assert(timeout_us > 0); }
/* Entrega la observacion elegida por cada escenario. */
lectura_velocidad_t sensor_optico_leer(void)
{
    velocidad_virtual.tiempo_lectura_us = tiempo_virtual_us;
    if (!congelar_pulso_virtual) velocidad_virtual.ultimo_pulso_us = tiempo_virtual_us;
    return velocidad_virtual;
}
/* Sustituye instalacion PWM del servo. */
esp_err_t servo_freno_iniciar(const configuracion_hardware_t *parametros) { (void)parametros; return ESP_OK; }
/* Usa la conversion real y cuenta ordenes para comprobar los bloqueos del coordinador. */
esp_err_t servo_freno_ordenar(double angulo_deg)
{
    ++ordenes_servo;
    uint32_t pulso;
    if (!freno_convertir_pulso(&montaje, angulo_deg, &pulso)) return ESP_ERR_INVALID_ARG;
    angulo_virtual = angulo_deg;
    return ESP_OK;
}
/* Expone la orden simulada del servo. */
double servo_freno_angulo(void) { return angulo_virtual; }
/* Comprueba la liberacion comandada en el montaje simulado. */
bool servo_freno_liberado(void) { return angulo_virtual == montaje.servo_liberado_deg; }
/* Sustituye instalacion del puente. */
esp_err_t ledc_fade_func_install(int banderas) { (void)banderas; return ESP_OK; }
esp_err_t motor_iniciar(const configuracion_hardware_t *parametros) { (void)parametros; return ESP_OK; }
/* Cuenta ordenes para detectar una reactivacion indebida durante captura. */
esp_err_t motor_ordenar(double porcentaje, int64_t tiempo_us)
{
    (void)tiempo_us;
    ++ordenes_motor;
    if (falla_motor) return ESP_FAIL;
    if (porcentaje < 0 || porcentaje > montaje.motor_maximo_porcentaje) return ESP_ERR_INVALID_ARG;
    motor_virtual = porcentaje;
    return ESP_OK;
}
/* La vigilancia PWM real requiere comprobacion posterior en placa. */
bool motor_vigilar(int64_t tiempo_us) { (void)tiempo_us; return false; }
/* Expone el mando simulado. */
double motor_porcentaje(void) { return motor_virtual; }

/* Prepara valores exclusivamente simulados, nunca usados como calibracion del firmware. */
static void preparar_escenario(void)
{
    montaje = (configuracion_hardware_t){.sensor_gpio = 27,
        .pulsos_por_vuelta = 24, .ventana_pulsos = 24, .servo_gpio = 18, .servo_frecuencia_hz = 50,
        .servo_minimo_deg = 10, .servo_maximo_deg = 90, .servo_liberado_deg = 10,
        .servo_pulso_minimo_us = 1000, .servo_pulso_maximo_us = 1800,
        .motor_enable_gpio = 19, .motor_entrada1_gpio = 21, .motor_entrada2_gpio = 22,
        .motor_frecuencia_hz = 1000, .motor_maximo_porcentaje = 30, .motor_maximo_impulso_ms = 15000};
    ensayo = (configuracion_ensayo_t){20, 1000, 300};
    hardware_listo = true;
    motivo_hardware = "simulacion";
    registrando = cerrando = false;
    acelerando = freno_pendiente = false;
    angulo_virtual = NAN;
    motor_virtual = 0;
    falla_motor = false;
    congelar_pulso_virtual = false;
    ordenes_motor = ordenes_servo = cantidad_mensajes = 0;
    limite_mensajes = 256;
    tiempo_virtual_us = 5000000000LL;
    velocidad_virtual = (lectura_velocidad_t){.estado = VELOCIDAD_VALIDA, .velocidad_rpm = 1000};
}

/* Recorre impulso, corte, cambio de freno y cierre usando el coordinador original. */
static void recorrido_completo(void)
{
    ejecutar_comando("STATUS");
    ejecutar_comando("FRENO 10");
    ejecutar_comando("MOTOR 20");
    assert(motor_virtual == 20);
    iniciar_registro();
    assert(registrando && motor_virtual == 0 && muestras_enviadas == 1);
    tiempo_virtual_us += 20000;
    ejecutar_comando("FRENO 40");
    adquirir_muestra();
    tiempo_virtual_us += 20000;
    adquirir_muestra();
    ejecutar_comando("STOP");
    assert(!registrando && cerrando && angulo_virtual == 10);
    intentar_cierre();
    assert(!cerrando && strstr(mensajes[cantidad_mensajes - 1], "\"completo\":true"));
}

/* Configura el PID simulado (curva 30-80 grados), aplica las mejoras pedidas y deja el ensayo
 * grabando; la rampa empieza en la primera muestra porque la espera es 0. */
static void iniciar_pid(double rpm, const char *const *mejoras)
{
    ensayo.duracion_ms = 10000;
    angulo_virtual = 10;
    velocidad_virtual = (lectura_velocidad_t){.estado = VELOCIDAD_VALIDA, .velocidad_rpm = rpm};
    ejecutar_comando("PID 0.01 0.001 0");
    ejecutar_comando("PIDM 10 0.1 300");
    ejecutar_comando("PIDR 600 30 80");
    ejecutar_comando("PIDP 30 0.1");
    ejecutar_comando("PIDP 80 1");
    for (; mejoras && *mejoras; ++mejoras) {
        unsigned antes = cantidad_mensajes;
        ejecutar_comando(*mejoras);
        assert(cantidad_mensajes == antes + 1 && strstr(mensajes[antes], "PID_CONFIG"));
    }
    ejecutar_comando("ENSAYOPID 20 0");
    for (unsigned j = 0; j < 5; ++j) {
        tiempo_virtual_us += 500000;
        vigilar_ensayo_automatico(tiempo_virtual_us);
    }
    assert(registrando && modo_pid && pid_inicio_us >= 0);
}

/* Entrega una lectura valida al lazo, un periodo despues de la anterior. */
static void muestra_pid(double rpm)
{
    tiempo_virtual_us += 20000;
    velocidad_virtual = (lectura_velocidad_t){.estado = VELOCIDAD_VALIDA, .velocidad_rpm = rpm};
    adquirir_muestra();
}

/* Lee la ultima fila CSV del modo PID (10 columnas), saltando mensajes JSON posteriores. */
typedef struct { double angulo, u, perturbacion; int region, antibloqueo; } fila_pid_t;
static fila_pid_t ultima_fila_pid(void)
{
    fila_pid_t fila;
    double tiempo, rpm, referencia, error;
    int saturado;
    for (unsigned j = cantidad_mensajes; j-- > 0;) {
        if (sscanf(mensajes[j], "%lf,%lf,%lf,%lf,%lf,%lf,%d,%d,%lf,%d", &tiempo, &fila.angulo, &rpm,
            &referencia, &error, &fila.u, &saturado, &fila.region, &fila.perturbacion, &fila.antibloqueo) == 10)
            return fila;
    }
    assert(!"sin fila PID de 10 columnas");
    return fila;
}

/* Las ganancias del nucleo son float: compara con la misma precision. */
static bool ganancias(float kp, float ki) { return controlador.kp == kp && controlador.ki == ki; }

/* Reproduce solo las lecturas de consola aportadas; no reconstruye pulsos no registrados. */
static void reproducir_mediciones_observadas(const char *ruta, unsigned numero_traza,
    int64_t tiempo_aceptacion_ms)
{
    FILE *archivo = fopen(ruta, "r");
    assert(archivo);
    char linea[256];
    assert(fgets(linea, sizeof(linea), archivo)); /* Cabecera CSV. */
    preparar_escenario();
    ejecutar_comando("FRENO 10");
    ejecutar_comando("ENSAYO 20 80 40");
    int64_t inicio_virtual_us = tiempo_virtual_us;
    unsigned lecturas_reproducidas = 0;
    while (fgets(linea, sizeof(linea), archivo)) {
        unsigned traza;
        unsigned tiempo_medicion_ms;
        char velocidad_texto[128];
        assert(sscanf(linea, "%u,%u,%127s", &traza, &tiempo_medicion_ms, velocidad_texto) == 3);
        char *final_velocidad;
        double velocidad_rpm = strtod(velocidad_texto, &final_velocidad);
        assert(final_velocidad != velocidad_texto && !*final_velocidad);
        if (traza != numero_traza || registrando) continue;
        tiempo_virtual_us = inicio_virtual_us + tiempo_medicion_ms * 1000;
        velocidad_virtual = (lectura_velocidad_t){.estado = VELOCIDAD_VALIDA, .velocidad_rpm = velocidad_rpm};
        vigilar_ensayo_automatico(tiempo_virtual_us);
        ++lecturas_reproducidas;
        if (registrando) assert(tiempo_medicion_ms == tiempo_aceptacion_ms);
    }
    assert(!ferror(archivo));
    fclose(archivo);
    assert(lecturas_reproducidas >= 5 && !acelerando && registrando && motor_virtual == 0);
}

/* Selecciona escenarios independientes con aserciones sobre comportamiento observable. */
int main(int cantidad_argumentos, char **argumentos)
{
    assert(cantidad_argumentos == 2 || cantidad_argumentos == 3);
    const char *escenario = argumentos[1];
    preparar_escenario();
    estimador_velocidad_t estimador;
    estimador_reiniciar(&estimador);
    if (!strcmp(escenario, "velocidad")) {
        assert(isnan(estimador_leer(&estimador, 0, 24, 1, 10000).velocidad_rpm));
        estimador_registrar(&estimador, 0, 0, 10000);
        assert(estimador_leer(&estimador, 0, 24, 1, 10000).estado == VELOCIDAD_ESPERANDO);
        estimador_registrar(&estimador, 2500, 0, 10000);
        assert(fabs(estimador_leer(&estimador, 2500, 24, 1, 10000).velocidad_rpm - 1000) < 1e-10);
        assert(estimador_leer(&estimador, 3000, 24, 1, 10000).ultimo_pulso_us == 2500);
        assert(estimador_leer(&estimador, 4000, 24, 1, 10000).ultimo_pulso_us == 2500);
        estimador_registrar(&estimador, 5000, 0, 10000);
        assert(estimador_leer(&estimador, 5000, 24, 1, 10000).ultimo_pulso_us == 5000);
    } else if (!strcmp(escenario, "promedio")) {
        /* Ranuras desiguales: intervalos 2000/3000 alternados promedian una vuelta exacta. */
        int64_t tiempo = 0;
        estimador_registrar(&estimador, tiempo, 0, 10000);
        for (int indice = 0; indice < 24; ++indice) {
            tiempo += indice % 2 ? 3000 : 2000;
            estimador_registrar(&estimador, tiempo, 0, 10000);
        }
        assert(fabs(estimador_leer(&estimador, tiempo, 24, 24, 10000).velocidad_rpm - 1000) < 1e-9);
        assert(fabs(estimador_leer(&estimador, tiempo, 24, 1, 10000).velocidad_rpm - 60000000.0 / 24 / 3000) < 1e-9);
        assert(fabs(estimador_leer(&estimador, tiempo, 24, 64, 10000).velocidad_rpm - 1000) < 1e-9);
        estimador_registrar(&estimador, tiempo + 2500, 0, 10000);  /* un intervalo mas */
        estimador_registrar(&estimador, tiempo + 20000, 0, 10000); /* pausa: reinicia la ventana */
        assert(estimador_leer(&estimador, tiempo + 20000, 24, 24, 10000).estado == VELOCIDAD_ESPERANDO);
        estimador_registrar(&estimador, tiempo + 25000, 0, 10000);
        assert(estimador_leer(&estimador, tiempo + 25000, 24, 24, 10000).velocidad_rpm == 500);
        montaje.ventana_pulsos = 0; assert(hardware_validar(&montaje));
        montaje.ventana_pulsos = ESTIMADOR_VENTANA_MAXIMA + 1; assert(hardware_validar(&montaje));
    } else if (!strcmp(escenario, "rechazo_pulsos")) {
        estimador_registrar(&estimador, 10000, 100, 10000);
        estimador_registrar(&estimador, 10000, 100, 10000);
        estimador_registrar(&estimador, 10001, 100, 10000);
        estimador_registrar(&estimador, 9900, 100, 10000);
        estimador_registrar(&estimador, 12500, 100, 10000);
        assert(estimador.pulsos_rechazados == 3);
        assert(estimador_leer(&estimador, 12500, 24, 1, 10000).velocidad_rpm == 1000);
    } else if (!strcmp(escenario, "timeout")) {
        estimador_registrar(&estimador, 0, 0, 10000);
        estimador_registrar(&estimador, 2500, 0, 10000);
        assert(estimador_leer(&estimador, 12499, 24, 1, 10000).estado == VELOCIDAD_VALIDA);
        assert(estimador_leer(&estimador, 12500, 24, 1, 10000).velocidad_rpm == 0);
        estimador_registrar(&estimador, 20000, 0, 10000);
        assert(estimador_leer(&estimador, 20000, 24, 1, 10000).estado == VELOCIDAD_ESPERANDO);
        estimador_registrar(&estimador, 25000, 0, 10000);
        assert(estimador_leer(&estimador, 25000, 24, 1, 10000).velocidad_rpm == 500);
    } else if (!strcmp(escenario, "reloj_64bits")) {
        estimador_registrar(&estimador, 5000000000LL, 0, 10000);
        estimador_registrar(&estimador, 5000002500LL, 0, 10000);
        assert(estimador_leer(&estimador, 5000002500LL, 24, 1, 10000).velocidad_rpm == 1000);
        estimador_reiniciar(&estimador);
        assert(!estimador.tiene_intervalo && !estimador.tiene_pulso);
    } else if (!strcmp(escenario, "conversion")) {
        uint32_t pulso;
        assert(freno_convertir_pulso(&montaje, 50, &pulso) && pulso == 1400);
        montaje.servo_pulso_minimo_us = 1800; montaje.servo_pulso_maximo_us = 1000;
        assert(freno_convertir_pulso(&montaje, 10, &pulso) && pulso == 1800);
        assert(!freno_convertir_pulso(&montaje, NAN, &pulso));
        assert(!freno_convertir_pulso(&montaje, 91, &pulso));
    } else if (!strcmp(escenario, "comandos")) {
        const char *invalidos[] = {"", "START", "CAL", "CAL +", "START ahora", "MOTOR nan", "FRENO inf", "CONFIG 20 100 20 extra", "MOTOR 10abc", "MOTOR 1e999"};
        for (unsigned indice = 0; indice < sizeof(invalidos) / sizeof(invalidos[0]); ++indice)
            assert(comando_interpretar(invalidos[indice]).tipo == COMANDO_INVALIDO);
        assert(comando_interpretar("  FRENO 40.5 ").valores[0] == 40.5);
        assert(comando_interpretar("CONFIG").tipo == COMANDO_CONFIG_CONSULTA);
        comando_t automatico = comando_interpretar("ENSAYO 60 80 0");
        assert(automatico.tipo == COMANDO_ENSAYO && automatico.valores[1] == 80);
        assert(comando_interpretar("ENSAYO 60 80").tipo == COMANDO_INVALIDO);
    } else if (!strcmp(escenario, "configuracion")) {
        configuracion_ensayo_t resultado;
        comando_t comando = comando_interpretar("CONFIG 20 1000 300");
        assert(comando_configuracion(&comando, 0, &resultado));
        const char *invalidos[] = {"CONFIG 1 1000 300", "CONFIG 20.5 1000 300", "CONFIG 20 10 300", "CONFIG 20 4000000 300", "CONFIG 20 1000 0"};
        for (unsigned indice = 0; indice < sizeof(invalidos) / sizeof(invalidos[0]); ++indice) {
            comando = comando_interpretar(invalidos[indice]); assert(!comando_configuracion(&comando, 0, &resultado));
        }
    } else if (!strcmp(escenario, "temporizacion")) {
        reloj_registro_iniciar(&reloj, 5000000000LL);
        assert(reloj_registro_muestrear(&reloj, 5000000000LL, 20));
        assert(!reloj_registro_muestrear(&reloj, 5000000001LL, 20));
        assert(reloj_registro_muestrear(&reloj, 5000061000LL, 20));
        assert(reloj.muestras_producidas == 2 && reloj.vencimientos_perdidos == 2);
        assert(reloj.intervalo_maximo_us == 61000);
        reloj_registro_cerrar(&reloj, 5000100000LL, 20);
        assert(reloj.vencimientos_perdidos == 3);
    } else if (!strcmp(escenario, "hardware")) {
        assert(hardware_validar(&montaje) == NULL);
        montaje.servo_gpio = 27; assert(hardware_validar(&montaje));
        montaje.servo_gpio = 34; assert(hardware_validar(&montaje));
        montaje.servo_gpio = 18; montaje.sensor_gpio = 6; assert(hardware_validar(&montaje));
        montaje.sensor_gpio = 27; montaje.servo_liberado_deg = 100; assert(hardware_validar(&montaje));
        montaje.servo_liberado_deg = 10; montaje.motor_maximo_porcentaje = 0; assert(hardware_validar(&montaje));
    } else if (!strcmp(escenario, "inicio_bloqueado")) {
        iniciar_registro(); assert(!registrando && ordenes_motor == 0);
        angulo_virtual = 10; hardware_listo = false;
        iniciar_registro(); assert(!registrando && ordenes_motor == 0);
        hardware_listo = true; velocidad_virtual.estado = VELOCIDAD_ESPERANDO;
        iniciar_registro(); assert(!registrando && ordenes_motor == 0);
    } else if (!strcmp(escenario, "recorrido") || !strcmp(escenario, "trama")) {
        recorrido_completo();
        if (!strcmp(escenario, "trama"))
            for (unsigned indice = 0; indice < cantidad_mensajes; ++indice) puts(mensajes[indice]);
    } else if (!strcmp(escenario, "ensayo_automatico")) {
        ejecutar_comando("ENSAYO 20 80 0");       /* sin freno liberado: no arranca */
        assert(!acelerando && motor_virtual == 0);
        ejecutar_comando("FRENO 10");
        ejecutar_comando("ENSAYO 20 200 0");      /* angulo fuera de calibracion */
        assert(!acelerando && motor_virtual == 0);
        ejecutar_comando("ENSAYO 20 80 40");
        assert(acelerando && motor_virtual == 20);
        for (int velocidad_rpm = 200; velocidad_rpm <= 1000; velocidad_rpm += 200) {
            velocidad_virtual.velocidad_rpm = velocidad_rpm; tiempo_virtual_us += 500000;
            vigilar_ensayo_automatico(tiempo_virtual_us);
            assert(acelerando && !registrando);
        }
        for (int indice_muestra = 0; indice_muestra < 3; ++indice_muestra) {
            velocidad_virtual.velocidad_rpm = 1005; tiempo_virtual_us += 500000;
            vigilar_ensayo_automatico(tiempo_virtual_us);
            assert(acelerando && !registrando);
        }
        tiempo_virtual_us += 499999; vigilar_ensayo_automatico(tiempo_virtual_us);
        assert(acelerando && !registrando);      /* Cuatro lecturas: aun no corta. */
        unsigned mensajes_antes_inicio = cantidad_mensajes;
        tiempo_virtual_us += 1; vigilar_ensayo_automatico(tiempo_virtual_us);
        assert(!acelerando && registrando && motor_virtual == 0 && angulo_virtual == 10);
        assert(strstr(mensajes[mensajes_antes_inicio], "\"decision\":\"aceptada\""));
        assert(strstr(mensajes[mensajes_antes_inicio + 1], "\"evento\":\"velocidad_maxima\""));
        assert(strstr(mensajes[mensajes_antes_inicio + 1], "\"valor\":1000.000"));
        tiempo_virtual_us += 20000; vigilar_ensayo_automatico(tiempo_virtual_us);
        assert(angulo_virtual == 10);             /* espera de 40 ms */
        tiempo_virtual_us += 20000; vigilar_ensayo_automatico(tiempo_virtual_us);
        assert(angulo_virtual == 80 && registrando);
        ejecutar_comando("STOP");
        assert(!registrando && angulo_virtual == 10);
        ejecutar_comando("ENSAYO 20 80 0"); assert(!acelerando);  /* cierre pendiente */
        intentar_cierre();
        ejecutar_comando("ENSAYO 20 80 0"); assert(acelerando);
        motor_virtual = 0; vigilar_ensayo_automatico(tiempo_virtual_us);  /* corte externo */
        assert(!acelerando && !registrando);
        assert(strstr(mensajes[cantidad_mensajes - 1], "velocidad_maxima_no_alcanzada"));
    } else if (!strcmp(escenario, "estabilidad_bajada") || !strcmp(escenario, "estabilidad_subida")) {
        ejecutar_comando("FRENO 10");
        ejecutar_comando("ENSAYO 20 80 40");
        velocidad_virtual.velocidad_rpm = 1000;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        for (unsigned indice_muestra = 0; indice_muestra < 3; ++indice_muestra) {
            tiempo_virtual_us += 500000;
            vigilar_ensayo_automatico(tiempo_virtual_us);
            assert(acelerando && !registrando);
        }
        velocidad_virtual.velocidad_rpm = !strcmp(escenario, "estabilidad_bajada") ? 900 : 1100;
        tiempo_virtual_us += 500000;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        assert(acelerando && !registrando && motor_virtual == 20); /* Reinicia al salir por cualquier lado. */
        for (unsigned indice_muestra = 0; indice_muestra < 3; ++indice_muestra) {
            tiempo_virtual_us += 500000;
            vigilar_ensayo_automatico(tiempo_virtual_us);
            assert(acelerando && !registrando);
        }
        tiempo_virtual_us += 499999;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        assert(acelerando && !registrando);
        tiempo_virtual_us += 1;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        assert(!acelerando && registrando && motor_virtual == 0);
    } else if (!strcmp(escenario, "estabilidad_limites")) {
        ejecutar_comando("FRENO 10");
        ejecutar_comando("ENSAYO 20 80 40");
        velocidad_virtual.velocidad_rpm = 1000;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        for (unsigned indice_muestra = 0; indice_muestra < 4; ++indice_muestra) {
            velocidad_virtual.velocidad_rpm = indice_muestra % 2 ? 1070 : 930;
            tiempo_virtual_us += 500000;
            vigilar_ensayo_automatico(tiempo_virtual_us);
            if (indice_muestra < 3) assert(acelerando && !registrando);
        }
        assert(!acelerando && registrando && motor_virtual == 0);
    } else if (!strcmp(escenario, "estabilidad_cadencia")) {
        ejecutar_comando("FRENO 10");
        ejecutar_comando("ENSAYO 20 80 40");
        vigilar_ensayo_automatico(tiempo_virtual_us);
        for (unsigned indice_muestra = 0; indice_muestra < 499; ++indice_muestra) {
            tiempo_virtual_us += 1000;
            vigilar_ensayo_automatico(tiempo_virtual_us);
            assert(acelerando && !registrando); /* El bucle de 1 ms no aporta cinco lecturas. */
        }
        tiempo_virtual_us += 1000;
        vigilar_ensayo_automatico(tiempo_virtual_us); /* Segunda lectura. */
        congelar_pulso_virtual = true;
        for (unsigned indice_muestra = 0; indice_muestra < 6; ++indice_muestra) {
            tiempo_virtual_us += 500000;
            vigilar_ensayo_automatico(tiempo_virtual_us);
            assert(acelerando && !registrando); /* Sin pulso nuevo no avanza el conteo. */
        }
        congelar_pulso_virtual = false;
        vigilar_ensayo_automatico(tiempo_virtual_us); /* Tercera lectura. */
        tiempo_virtual_us += 500000;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        assert(acelerando && !registrando);
        tiempo_virtual_us += 500000;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        assert(!acelerando && registrando && motor_virtual == 0);
    } else if (!strcmp(escenario, "errores_parametros")) {
        ejecutar_comando("FRENO 10");
        ejecutar_comando("ENSAYO 20 200 40");
        ejecutar_comando("CONFIG 25 5000 150");
        assert(!registrando && ensayo.periodo_ms == 25 && ensayo.duracion_ms == 5000 && ensayo.timeout_ms == 150);
        for (unsigned indice_mensaje = 0; indice_mensaje < cantidad_mensajes; ++indice_mensaje)
            puts(mensajes[indice_mensaje]);
    } else if (!strcmp(escenario, "diagnostico_estabilidad")) {
        ejecutar_comando("FRENO 10");
        ejecutar_comando("ENSAYO 20 80 40");
        vigilar_ensayo_automatico(tiempo_virtual_us);
        unsigned mensajes_anteriores = cantidad_mensajes;
        tiempo_virtual_us += 1000;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        assert(cantidad_mensajes == mensajes_anteriores); /* No informa cada vuelta del bucle. */
        tiempo_virtual_us += 499000;
        velocidad_virtual.velocidad_rpm = 1070;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        tiempo_virtual_us += 500000;
        velocidad_virtual.velocidad_rpm = 1100;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        tiempo_virtual_us += 1000;
        velocidad_virtual.velocidad_rpm = NAN;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        mensajes_anteriores = cantidad_mensajes;
        for (unsigned indice_muestra = 0; indice_muestra < 99; ++indice_muestra) {
            tiempo_virtual_us += 1000;
            vigilar_ensayo_automatico(tiempo_virtual_us);
        }
        assert(cantidad_mensajes == mensajes_anteriores);
        velocidad_virtual.velocidad_rpm = 1100;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        assert(cantidad_mensajes == mensajes_anteriores && !registrando);
        tiempo_virtual_us += 400000;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        for (unsigned indice_muestra = 0; indice_muestra < 4; ++indice_muestra) {
            tiempo_virtual_us += 500000;
            vigilar_ensayo_automatico(tiempo_virtual_us);
        }
        assert(registrando && motor_virtual == 0);
        for (unsigned indice_mensaje = 0; indice_mensaje < cantidad_mensajes; ++indice_mensaje)
            puts(mensajes[indice_mensaje]);
    } else if (!strcmp(escenario, "diagnostico_invalido_sostenido")) {
        ejecutar_comando("FRENO 10");
        ejecutar_comando("ENSAYO 20 80 40");
        velocidad_virtual.velocidad_rpm = NAN;
        vigilar_ensayo_automatico(tiempo_virtual_us);
        unsigned mensajes_anteriores = cantidad_mensajes;
        for (unsigned indice_muestra = 0; indice_muestra < 1000; ++indice_muestra) {
            tiempo_virtual_us += 1000;
            vigilar_ensayo_automatico(tiempo_virtual_us);
        }
        assert(cantidad_mensajes == mensajes_anteriores + 2);
        assert(acelerando && !registrando && lecturas_estables == 0);
    } else if (!strcmp(escenario, "estabilidad_observada")) {
        assert(cantidad_argumentos == 3);
        reproducir_mediciones_observadas(argumentos[2], 1, 15000);
        reproducir_mediciones_observadas(argumentos[2], 2, 21500);
        reproducir_mediciones_observadas(argumentos[2], 3, 12900);
        reproducir_mediciones_observadas(argumentos[2], 4, 20800);
    } else if (!strcmp(escenario, "estabilidad_lecturas_invalidas")) {
        const lectura_velocidad_t lecturas_invalidas[] = {
            {.estado = VELOCIDAD_ESPERANDO, .velocidad_rpm = 1000},
            {.estado = VELOCIDAD_SIN_PULSOS, .velocidad_rpm = 0},
            {.estado = VELOCIDAD_VALIDA, .velocidad_rpm = NAN},
            {.estado = VELOCIDAD_VALIDA, .velocidad_rpm = INFINITY},
            {.estado = VELOCIDAD_VALIDA, .velocidad_rpm = 0},
            {.estado = VELOCIDAD_VALIDA, .velocidad_rpm = -10}
        };
        for (unsigned indice_lectura = 0;
             indice_lectura < sizeof(lecturas_invalidas) / sizeof(lecturas_invalidas[0]); ++indice_lectura) {
            preparar_escenario();
            ejecutar_comando("FRENO 10");
            ejecutar_comando("ENSAYO 20 80 40");
            vigilar_ensayo_automatico(tiempo_virtual_us);
            for (unsigned indice_muestra = 0; indice_muestra < 3; ++indice_muestra) {
                tiempo_virtual_us += 500000;
                vigilar_ensayo_automatico(tiempo_virtual_us);
                assert(acelerando && !registrando);
            }
            velocidad_virtual = lecturas_invalidas[indice_lectura];
            vigilar_ensayo_automatico(tiempo_virtual_us);
            assert(acelerando && !registrando);
            velocidad_virtual = (lectura_velocidad_t){.estado = VELOCIDAD_VALIDA, .velocidad_rpm = 1000};
            tiempo_virtual_us += 500000;
            vigilar_ensayo_automatico(tiempo_virtual_us); /* Recuperacion: primera lectura de cinco. */
            for (unsigned indice_muestra = 0; indice_muestra < 3; ++indice_muestra) {
                tiempo_virtual_us += 500000;
                vigilar_ensayo_automatico(tiempo_virtual_us);
                assert(acelerando && !registrando);
            }
            tiempo_virtual_us += 500000;
            vigilar_ensayo_automatico(tiempo_virtual_us);
            assert(!acelerando && registrando && motor_virtual == 0);
        }
    } else if (!strcmp(escenario, "pid_config_incompleta")) {
        angulo_virtual=10;
        ejecutar_comando("ENSAYOPID 20 0");
        assert(motor_virtual==0 && !acelerando && !registrando);
        assert(strstr(mensajes[cantidad_mensajes-1],"falta_configuracion_PID"));
    } else if (!strcmp(escenario, "pid_cierre")) {
        ensayo.duracion_ms=10000;
        angulo_virtual=10;
        ejecutar_comando("PID 0.01 0.001 0");
        ejecutar_comando("PIDM 10 0.1 300");
        ejecutar_comando("PIDR 600 30 80");
        ejecutar_comando("PIDP 30 0.1");
        ejecutar_comando("PIDP 80 1");
        ejecutar_comando("ENSAYOPID 20 0");
        assert(acelerando && motor_virtual==20);
        for (unsigned j=0;j<5;++j) {
            tiempo_virtual_us+=500000; vigilar_ensayo_automatico(tiempo_virtual_us);
        }
        assert(registrando && motor_virtual==0 && modo_pid && !freno_pendiente);
        assert(angulo_virtual>=30 && angulo_virtual<=80);
        unsigned antes=ordenes_servo;
        ejecutar_comando("FRENO 40"); assert(ordenes_servo==antes);
        velocidad_virtual.estado=VELOCIDAD_SIN_PULSOS; velocidad_virtual.velocidad_rpm=0;
        /* Dos faltas breves de medida separadas por cero no suman un fallo
         * persistente, y cada una reinicia el segundo continuo de parada. */
        for (unsigned j=0;j<5;++j) { tiempo_virtual_us+=20000; adquirir_muestra(); }
        velocidad_virtual.estado=VELOCIDAD_ESPERANDO; velocidad_virtual.velocidad_rpm=NAN;
        for (unsigned j=0;j<2;++j) { tiempo_virtual_us+=20000; adquirir_muestra(); }
        assert(registrando && pid_cero_us<0);
        velocidad_virtual.estado=VELOCIDAD_SIN_PULSOS; velocidad_virtual.velocidad_rpm=0;
        for (unsigned j=0;j<15;++j) { tiempo_virtual_us+=20000; adquirir_muestra(); }
        assert(registrando && pid_invalida_us<0);
        velocidad_virtual.estado=VELOCIDAD_ESPERANDO; velocidad_virtual.velocidad_rpm=NAN;
        tiempo_virtual_us+=20000; adquirir_muestra();
        assert(registrando && pid_cero_us<0);
        velocidad_virtual.estado=VELOCIDAD_SIN_PULSOS; velocidad_virtual.velocidad_rpm=0;
        for (unsigned j=0;j<51;++j) { tiempo_virtual_us+=20000; adquirir_muestra(); }
        assert(!registrando && cerrando && angulo_virtual==10 && motor_virtual==0);
        assert(muestras_enviadas==reloj.muestras_producidas);
        intentar_cierre();
        assert(strstr(mensajes[cantidad_mensajes-1],"\"completo\":true"));
    } else if (!strcmp(escenario, "pid_mejoras_comandos")) {
        /* PIDG, PIDX y PIDA: validacion, reinicio con PID, bloqueo en captura y CSV de 10 columnas. */
        angulo_virtual = 10;
        ejecutar_comando("PID 0.01 0.001 0");
        const char *validos[] = {"PIDG 0.05 0.005 1380", "PIDX 5 1000", "PIDA 2.65 5 143"};
        for (unsigned j = 0; j < 3; ++j) {
            ejecutar_comando(validos[j]);
            assert(strstr(mensajes[cantidad_mensajes - 1], "PID_CONFIG"));
        }
        assert(pid_umbral_rpm == 1380 && pid_kp_alta == 0.05 && pid_ki_alta == 0.005);
        assert(pid_perturbacion_deg == 5 && pid_perturbacion_inicio_ms == 1000);
        assert(pid_antibloqueo_k == 2.65 && pid_antibloqueo_n == 5 && pid_antibloqueo_liberacion_ms == 143);
        const char *invalidos[] = {"PIDG -1 0 1000", "PIDG 0.1 0.01 -5", "PIDX 50 1000", "PIDX 5 -1",
            "PIDA -1 5 143", "PIDA 2 0 143", "PIDA 2 30 143", "PIDA 2 5 0", "PIDA 2 2.5 143",
            "PIDG 1 2", "PIDX 5"};
        for (unsigned j = 0; j < sizeof(invalidos) / sizeof(invalidos[0]); ++j) {
            ejecutar_comando(invalidos[j]);
            assert(strstr(mensajes[cantidad_mensajes - 1], "\"tipo\":\"error\""));
        }
        assert(pid_umbral_rpm == 1380 && pid_perturbacion_deg == 5 && pid_antibloqueo_n == 5);
        ejecutar_comando("PID 0.01 0.001 0");
        assert(pid_umbral_rpm == 0 && pid_perturbacion_deg == 0 && pid_antibloqueo_k == 0);
        iniciar_pid(1000, NULL);
        ejecutar_comando("PIDX 5 1000");
        assert(strstr(mensajes[cantidad_mensajes - 1], "PID_requiere_reposo") && pid_perturbacion_deg == 0);
        bool cabecera = false, grupo_mejoras = false;
        for (unsigned j = 0; j < cantidad_mensajes; ++j) {
            cabecera |= !strcmp(mensajes[j], "tiempo_ms,freno_deg,velocidad_rpm,referencia_rpm,error_rpm,"
                "control_norm,saturado,region,perturbacion_deg,antibloqueo");
            grupo_mejoras |= strstr(mensajes[j], "\"grupo\":\"mejoras\"") != NULL;
        }
        assert(cabecera && grupo_mejoras);
        fila_pid_t fila = ultima_fila_pid();
        assert(fila.region == 0 && fila.perturbacion == 0 && fila.antibloqueo == 0);
    } else if (!strcmp(escenario, "pid_regiones")) {
        /* Ganancias por region con histeresis del 5 %; el integral se conserva al conmutar. */
        const char *mejoras[] = {"PIDG 0.05 0.005 1380", NULL};
        iniciar_pid(2000, mejoras);
        assert(pid_region == 1 && ganancias(0.05f, 0.005f));
        muestra_pid(1400);
        assert(pid_region == 1 && ultima_fila_pid().region == 1);
        controlador.integral = 0.2;
        muestra_pid(1300);
        assert(pid_region == 0 && ganancias(0.01f, 0.001f));
        assert(fabs(controlador.integral - 0.2) < 0.01 && ultima_fila_pid().region == 0);
        muestra_pid(1400);
        assert(pid_region == 0);
        muestra_pid(1460);
        assert(pid_region == 1 && ganancias(0.05f, 0.005f));
    } else if (!strcmp(escenario, "pid_perturbacion")) {
        /* +5 grados desde 100 ms despues del inicio de la rampa, solo con el freno aplicado. */
        const char *mejoras[] = {"PIDX 5 100", NULL};
        iniciar_pid(1000, mejoras);
        for (unsigned j = 0; j < 4; ++j) {
            muestra_pid(1000);
            assert(ultima_fila_pid().perturbacion == 0);
        }
        muestra_pid(1000);
        fila_pid_t fila = ultima_fila_pid();
        assert(pid_u > 0 && fila.perturbacion == 5);
        assert(fabs(angulo_virtual - (pid_angulo(pid_u) + 5)) < 1e-9 && fabs(fila.angulo - angulo_virtual) < 1e-3);
        muestra_pid(100);
        fila = ultima_fila_pid();
        assert(pid_u == 0 && fila.perturbacion == 0 && angulo_virtual == 10);
    } else if (!strcmp(escenario, "pid_antibloqueo")) {
        /* Libera el freno ante una caida que la friccion y el freno no explican, sin reactivarse. */
        const char *mejoras[] = {"PIDA 2.65 5 100", NULL};
        iniciar_pid(1000, mejoras);
        for (unsigned j = 0; j < 6; ++j) muestra_pid(1000 - 5.0 * j);
        assert(!pid_antibloqueo_activo && pid_antibloqueo_activaciones == 0);
        const double caida[] = {900, 700, 400, 100};
        for (unsigned j = 0; j < 4 && !pid_antibloqueo_activo; ++j) muestra_pid(caida[j]);
        assert(pid_antibloqueo_activo && pid_antibloqueo_activaciones == 1);
        assert(angulo_virtual == 10 && pid_u == 0 && ultima_fila_pid().antibloqueo == 1);
        double integral = controlador.integral;
        for (unsigned j = 0; j < 4; ++j) {
            muestra_pid(80 - 10.0 * j);
            assert(pid_antibloqueo_activo && pid_antibloqueo_activaciones == 1 && angulo_virtual == 10);
        }
        assert(controlador.integral == integral);
        muestra_pid(300);
        assert(!pid_antibloqueo_activo && ultima_fila_pid().antibloqueo == 0);
        for (unsigned j = 0; j < 4; ++j) muestra_pid(280 - 60.0 * j);
        assert(pid_antibloqueo_activaciones == 1);
    } else if (!strcmp(escenario, "bloqueos")) {
        angulo_virtual = 10; iniciar_registro();
        unsigned anteriores = ordenes_motor;
        ejecutar_comando("MOTOR 20"); assert(ordenes_motor == anteriores && motor_virtual == 0);
        ejecutar_comando("CONFIG 30 1000 300"); assert(ensayo.periodo_ms == 20);
        ejecutar_comando("FRENO 200"); assert(registrando && angulo_virtual == 10);
    } else if (!strcmp(escenario, "cola_llena")) {
        angulo_virtual = 10; iniciar_registro();
        limite_mensajes = cantidad_mensajes;
        tiempo_virtual_us += 20000; adquirir_muestra();
        assert(!registrando && cerrando && motor_virtual == 0 && angulo_virtual == 10);
        intentar_cierre(); assert(cerrando);
        limite_mensajes = 256; intentar_cierre();
        assert(!cerrando && strstr(mensajes[cantidad_mensajes-1], "\"completo\":false"));
    } else if (!strcmp(escenario, "fallo_corte")) {
        angulo_virtual = 10; iniciar_registro();
        unsigned anteriores = ordenes_servo;
        falla_motor = true; terminar_registro("STOP", true);
        assert(ordenes_servo == anteriores + 1);
        intentar_cierre(); assert(strstr(mensajes[cantidad_mensajes-1], "fallo_actuador"));
    } else return 2;
    return 0;
}
