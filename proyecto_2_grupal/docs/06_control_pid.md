# Modelo ajustado y ensayo de control

## Qué cambió

La identificación usa las 32 capturas completas: seis caídas libres para fricción,
22 frenados para ajuste y cuatro validaciones separadas. No se eliminaron ni
alteraron los CSV. Las versiones anteriores del modelo se copian a
`datos/<campaña>/modelos_anteriores/<fecha>/` antes de regenerarlo.

- `modelo_planta.m` llama a `identificar_csv.m`, que usa funciones base de MATLAB.
- Se reemplazó el ajuste libre de dos parámetros por un perfil de tiempos de
  respuesta. Para cada tiempo se estima la fuerza a partir de los datos y se
  impone que no disminuya al aumentar el ángulo.
- El horizonte de búsqueda temporal sale de los puntos positivos de los CSV:
  6,52 s en esta campaña. No representa una cota física del servo. También se
  evalúa respuesta instantánea; no se descarta una captura por estimar tau≈0.
- Se obtiene una respuesta efectiva por nivel de velocidad. Incluye la dinámica
  del montaje y del sensor, sin atribuir todo el retardo al servo.
- El costo robusto reduce el peso de residuos grandes conservando todas las
  capturas. Su escala se estima con las RPM anteriores al freno y un piso del
  3 % de la velocidad inicial. Son decisiones del ajuste, no errores del sensor
  medidos independientemente.
- La banda de sensibilidad del 5 % del costo muestra si muchos tiempos explican
  casi igual los datos. No es un intervalo de confianza estadístico.
- El freno se representa mediante una curva monótona por tramos. No se fuerza
  un contacto de 137° para aproximar el frenado suave.
- MATLAB exporta los cálculos y Matplotlib genera las figuras sin abrir ventanas.

## Resultado de la campaña actual

| Magnitud | Resultado |
|---|---:|
| Fricción c | 85,46 RPM/s |
| Fricción b | 0,09063 s⁻¹ |
| Tiempo efectivo, nivel alto | 35,6 ms |
| Banda de sensibilidad, alto | 0–81,1 ms; tiempo poco identificado |
| Tiempo efectivo, nivel bajo | 420 ms |
| Banda de sensibilidad, bajo | 366–553 ms |
| Frenado adicional a 159° | 3043 RPM/s |
| RMSE medio de validación anterior | 174,6 RPM |
| RMSE medio de validación actual | 110,3 RPM |
| Media del RMSE / RPM inicial de cada validación | 9,0 % |

La validación a 152° y velocidad baja predice parada a 0,66 s frente a 0,50 s
medidos. Mejoró el error de RPM global, pero no todos los tiempos de parada.
El modelo sigue siendo aproximado. Las ganancias iniciales no están validadas
experimentalmente. Tras elegir ajustes con estas validaciones, otras capturas
independientes deben comprobar su capacidad de predicción.

La transferencia de `modelo.json` es un equivalente nominal con una tau media,
para entrada normalizada de desaceleración. La simulación usa la curva completa
y una tau interpolada entre los niveles de velocidad. El control real usa la
inversa de esa curva para convertir la acción en grados. Una acción cero libera
el freno a 90°; una acción positiva menor que la primera fuerza caracterizada
usa el primer ángulo activo, sin inventar datos de contacto intermedios.

## Cómo ejecutarlo

Ejecutar desde `proyecto_2_grupal`.

1. Regenerar el modelo cuando cambien los CSV o la identificación:

   ```powershell
   python banco.py modelo --nombre identificacion_acrilico_20_40
   ```

2. Simular el controlador sin acceder al puerto ni mover hardware:

   ```powershell
   python banco.py control --nombre identificacion_acrilico_20_40 --simular --motor 35 --rampa 600 --periodo 20
   ```

3. Programar la ESP32 con la integración del PID:

   ```powershell
   python banco.py flashear -p COM12
   ```

4. Ejecutar el ensayo físico:

   ```powershell
   python banco.py control --nombre identificacion_acrilico_20_40 -p COM12 --motor 35 --rampa 600 --periodo 20
   ```

El programa pide Enter antes del arranque. Acelera hasta cumplir el criterio de
estabilidad, corta el motor, registra 300 ms de caída libre y toma las RPM
actuales como inicio de la rampa. El PID aplica la curva descendente hasta
detenerse. La ESP32 libera el freno al detectar ausencia de pulsos; tras un
segundo continuo en cero cierra el ensayo. Ctrl+C ordena STOP. El registro y la
aceleración mantienen cada uno su límite de 60 s. Si la rampa queda fuera de la
capacidad predicha de frenado, el firmware cancela el ensayo.

`--motor` es porcentaje PWM. `--rampa 600` significa reducir la referencia
600 RPM por segundo. `--periodo 20` son 20 ms entre pasos del controlador y filas.
`--max-freno` vale 155° inicialmente y permite limitar el recorrido de este ensayo
sin cambiar los límites generales de las pruebas manuales. Si el puerto difiere,
cambiar COM12; sin `-p` se detecta una placa USB-serie única.

Las ganancias iniciales se calculan con el retardo más lento identificado y la
fuerza disponible hasta el ángulo máximo elegido. Se inicia con Kd=0. El usuario
puede indicar `--kp`, `--ki` y `--kd` en unidades compatibles con rad/s. El PID
incluye anticipación de la fricción y la pendiente, saturación y anti-windup
sobre la acción total. Aumentar ganancias requiere comprobar el seguimiento
real; la simulación no acredita estabilidad del montaje físico.

Para comparar muestreos, repetir la simulación con `--periodo 40`. Para conservar
la gráfica sin abrir el visor nativo, añadir `--sin-abrir-grafica`.

## Archivos y protocolo

### Estudio de los tres terminos (apartado 2.5 del enunciado)

El estudio de Kp ya tiene dos valores experimentales. Para estudiar Ki y Kd,
se conserva Kp=0,00347449, motor 35 %, rampa 600 RPM/s, Ts=20 ms y maximo
155°. La anticipacion y el filtro derivativo se conservan sin cambios.

| Variante | Ki | Kd | Comparacion |
|---|---:|---:|---|
| BASE | 0,000209939 | 0 | PI de trabajo, dos capturas existentes |
| I0 | 0 | 0 | Proporcional con anticipacion; efecto de retirar integral |
| I4 | 0,000839756 | 0 | Integral cuatro veces mayor |
| D1 | 0,000209939 | 0,0001 | Derivada filtrada pequena |
| D3 | 0,000209939 | 0,0003 | Derivada filtrada mayor |

Ki original corresponde a Ti=Kp/Ki de unos 16,5 s, largo frente al frenado de
unos segundos. Multiplicarlo por cuatro reduce Ti a 4,1 s para observar su efecto.
Los Kd candidatos corresponden a Td=Kd/Kp de unos 29 y 86 ms. Con una pendiente
de 600 RPM/s, su contribucion derivativa estacionaria seria aproximadamente
-0,0063 y -0,0188 unidades de accion, respectivamente: cambios moderados frente
a la accion observada de alrededor de 0,15. No son ganancias finales ni
garantizan una mejora; se comparan contra Kd=0. El filtro se mantiene en unos
210 ms para no confundir su efecto con el de cambiar Kd.

```powershell
python banco.py control --nombre identificacion_acrilico_20_40 --estudio --listar
python banco.py control --nombre identificacion_acrilico_20_40 -p COM12 --estudio
```

Se requieren dos capturas completas por variante. Se reutilizan las referencias
compatibles que ya existen y se realizan dos pasadas en orden inverso, con Enter
antes de cada ensayo. Cada JSON incluye `caso_estudio` y las ganancias exactas.
Si una captura falla, se interrumpe la campana; el mismo comando la reanuda.
Solo se cuentan capturas con el mismo modelo, perfil y datos integros. Mantener
fuente y montaje, y comparar tambien las RPM iniciales efectivas: igual PWM no
garantiza igual velocidad inicial.

Comparar RMSE, IAE, sesgo, cambios de la orden del servo, saturacion y repetibilidad.
No seleccionar una variante por un solo RMSE menor ni combinar automaticamente
la mejor Ki y Kd sin validar esa combinacion. Conservar Kd=0 sigue siendo una
opcion si las comparaciones respaldan la justificacion tecnica. Este estudio
no sustituye los experimentos finales del apartado 2.6: lazo abierto frente a
cerrado, tres repeticiones por condicion y dos velocidades iniciales diferentes.

### Completar la comparacion A-F

Consultar cobertura sin conectar hardware:

```powershell
python banco.py control --nombre identificacion_acrilico_20_40 --listar
```

Reanudar solo los casos pendientes hasta tener dos capturas completas de cada uno:

```powershell
python banco.py control --nombre identificacion_acrilico_20_40 -p COM12 --pendientes
```

El orden prioriza F (40 ms). A corresponde a motor 35 %, rampa 600 y 20 ms;
B y C cambian la rampa a 450 y 900; D y E cambian el motor a 30 y 25 %;
F cambia el periodo a 40 ms. Se conservan maximo de 155° y ganancias iniciales.
Antes de cada ensayo pide Enter. Si falla uno, la campana se interrumpe;
se puede reanudar con el mismo comando. Solo cuentan capturas completas con
CSV presente, filas ordenadas, misma version del modelo y mismo perfil de control.
Las simulaciones y los intentos fallidos no cuentan.

La conexion resincroniza y reintenta STOP hasta tres veces, verificando despues
por STATUS que el motor este apagado y no haya ensayo activo. No se reenvian
automaticamente las ordenes que inician movimiento ni los puntos de la curva.
Cada intento deja tambien un archivo `.serial.txt` con las lineas recibidas,
incluida la configuracion inicial y la parada final. Si una fila no se puede
interpretar, se conserva con su motivo en `lineas_invalidas` del JSON. Se sigue
recibiendo hasta FIN, pero la captura no se declara completa si hubo lineas
invalidas o faltan filas. No se rellenan ni interpolan datos.

Las capturas de control se guardan en `datos/<campaña>/control/` como CSV, JSON y
PNG. `Sim_` identifica simulaciones y `PID_` mediciones. Los nombres son únicos;
no reemplazan las capturas de identificación. El JSON conserva el modelo, las
ganancias y los parámetros efectivos, y declara si el transporte fue completo.

El CSV añade a tiempo, ángulo ordenado y RPM: referencia, error real−referencia,
acción normalizada y saturación. Las gráficas muestran velocidad/referencia,
error y ángulo. El núcleo controla en rad/s y el registro muestra RPM.

Comandos serie nuevos, enviados automáticamente por `banco.py control`:

| Comando | Argumentos |
|---|---|
| PID | Kp Ki Kd; reinicia la configuración de curva y modelo |
| PIDM | c en rad/s², b en s⁻¹, desaceleración máxima en rad/s² |
| PIDR | pendiente RPM/s, ángulo activo mínimo y máximo |
| PIDF | constante del filtro derivativo, ms |
| PIDP | ángulo y fracción de desaceleración; puntos estrictamente crecientes |
| ENSAYOPID | motor %, espera inicial ms |

Las configuraciones se rechazan durante aceleración o registro. La placa exige
la configuración completa antes de arrancar. El PID se ejecuta en la tarea de
adquisición notificada por el temporizador, sin repetir muestras perdidas; una
demora mayor a dos períodos, fallo persistente de lectura o de actuador termina
el ensayo y libera el freno. Los ensayos anteriores `ENSAYO` conservan su CSV
de tres columnas y no ejecutan PID.

La actualizacion PWM del servo durante PID se entrega a una tarea en CPU1 con
cola de longitud uno: solo conserva la orden mas reciente. El controlador LEDC
del ESP32 espera la trama anterior dentro de una seccion critica; aislarlo evita
que esa espera bloquee el muestreo y las interrupciones opticas de CPU0. El CSV
registra el angulo solicitado, no una medida de la posicion real del servo.
