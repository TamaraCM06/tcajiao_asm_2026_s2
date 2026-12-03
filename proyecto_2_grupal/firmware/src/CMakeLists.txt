idf_component_register(SRCS "aplicacion.c" "hardware.c" "estimador_velocidad.c" "sensor_optico.c"
    "conversion_freno.c" "servo_freno.c" "motor.c" "pid_controller.c"
    "comandos.c" "protocolo_serial.c" "reloj_registro.c"
    INCLUDE_DIRS "../include"
    REQUIRES esp_driver_gpio esp_driver_ledc esp_driver_uart esp_timer esp_app_format)
