# 3. Ejecución, capturas y gráficas

## 3.1. Instalación (una vez por computadora)

Todo se corre desde proyecto_2_grupal con banco.py, igual en Linux y Windows: en Linux
`python banco.py <acción>` (en Debian/Ubuntu `python3`), en Windows (PowerShell) `py banco.py <acción>`.
banco.py encuentra ESP-IDF solo y detecta el puerto si hay una sola placa; no hace falta abrir la
"ESP-IDF PowerShell" ni ejecutar `export`.

**Linux**

~~~bash
# Arch/CachyOS
sudo pacman -S --needed gcc git make flex bison gperf python cmake ninja ccache dfu-util libusb
sudo usermod -aG uucp $USER
# Debian/Ubuntu
sudo apt install git wget flex bison gperf python3 python3-pip python3-venv cmake ninja-build \
    ccache libffi-dev libssl-dev dfu-util libusb-1.0-0 gcc
sudo usermod -aG dialout $USER
# ESP-IDF 5.5.5 (cualquier distribución)
git clone --depth 1 --branch v5.5.5 --recursive --shallow-submodules \
    https://github.com/espressif/esp-idf.git ~/esp/esp-idf
~/esp/esp-idf/install.sh esp32
~~~

Cerrar sesión y volver a entrar para que valga el permiso del puerto; después `python banco.py preparar`.

**Windows**

1. Instalar [Python 3](https://www.python.org/downloads/) (deja el comando `py`).
2. Instalar ESP-IDF **5.5.5** con el *ESP-IDF Tools Installer* en la ruta que propone (`C:\Espressif`).
   Si se instala en otra ruta, definir `IDF_PATH` (carpeta de esp-idf) e `IDF_TOOLS_PATH` (herramientas).
3. Instalar el driver USB de la placa (CP210x o CH340) y, en PowerShell, `py banco.py preparar`.
4. Para `banco.py pruebas` hace falta gcc: [MSYS2](https://www.msys2.org/), `pacman -S mingw-w64-ucrt-x86_64-gcc`
   y agregar `C:\msys64\ucrt64\bin` al PATH.

Para `banco.py modelo` hace falta MATLAB (R2019a o posterior) o GNU Octave en esa computadora.

La ventana de Matplotlib utiliza Qt mediante PySide6-Essentials. Después de actualizar el
repositorio, ejecutar otra vez `python banco.py preparar` para instalar esta dependencia en
el mismo Python que usa banco.py. La exportación del PNG sigue disponible sin abrir ventanas.

## 3.2. Ejecución

Ejecutar desde proyecto_2_grupal. El banco utiliza Python y el entorno ESP-IDF 5.5.5
ya configurado para programar la ESP32. La generación de una gráfica desde CSV también
funciona sin placa y sin ESP-IDF si Python tiene las dependencias instaladas.

| Acción | Comando | Resultado |
|---|---|---|
| Instalar dependencias de PC | python banco.py preparar | Instala PySerial, pytest, prompt_toolkit y Matplotlib |
| Compilar firmware | python banco.py compilar | Genera el firmware sin programar la placa |
| Programar ESP32 | python banco.py flashear | Detecta el puerto; se puede indicar -p COM5 o -p /dev/ttyUSB0 |
| Abrir consola | python banco.py consola --nombre Demo | Prepara el registro y libera el freno |
| Ejecutar ensayo en la consola | ensayo 40 152 | Acelera al 40 %, espera estabilidad, corta, registra y ordena el freno |
| Guardar figuras sin abrir el visor | python banco.py consola --nombre Demo --sin-abrir-grafica | Conserva CSV, JSON y PNG al finalizar |
| Regenerar una figura existente | python banco.py graficar --archivo datos/exploracion/20261130/Demo_m40_f152_10.csv | Lee el archivo y abre el PNG generado |
| Regenerar sin abrir el visor | python banco.py graficar --archivo datos/exploracion/20261130/Demo_m40_f152_10.csv --sin-abrir-grafica | Genera únicamente el PNG |
| Campaña de identificación | python banco.py pid | Barrido de velocidad, elige alta y baja, y corre los ensayos del plan uno por Enter ([ensayos y modelo](04_modelo.md)) |
| Modelo de la planta | python banco.py modelo --nombre identificacion_acrilico_20_40 | MATLAB (u Octave) sobre la campaña; deja modelo.json, tablas y figuras |
| Ensayo PID simulado | python banco.py control --simular | Sin placa; CSV, JSON, PNG y métricas en datos/<campaña>/control/ (Sim_) |
| Ensayo PID real | python banco.py control -p COM12 --motor 35 --rampa 600 | Pide Enter, corre la rampa e imprime IAE, RMSE, sesgo y saturación ([control PID](05_control.md)) |
| Lazo abierto con freno fijo | python banco.py control -p COM12 --motor 35 --lazo-abierto | Ángulo calculado para la rampa de 600 RPM/s; guarda LA_ con sus métricas |
| Cobertura de campañas | python banco.py control --listar · --estudio --listar · --final --listar | Cuántas capturas válidas tiene cada caso, sin placa |
| Campañas de control | python banco.py control -p COM12 --pendientes · --estudio · --final | Casos A-F, estudio de Ki/Kd y comparación final; se reanudan con el mismo comando |
| Mejoras | python banco.py control -p COM12 --regiones · --perturbacion 2 · --antibloqueo | Puntos extra ([control PID](05_control.md) §5.7); se combinan con --etiqueta |
| Predicción de un ensayo nuevo | python banco.py predecir --archivo datos/<captura>.csv | RMSE y paradas del modelo frente a lo medido, con figura |
| Artículo | articulo/compilar.sh | Regenera valores, tablas, figuras y resultados.md desde datos/ y compila el PDF |
| Ejecutar verificación en PC | python banco.py pruebas | Pruebas del núcleo C y herramientas Python; no mueve el hardware |

## 3.3. Datos y frecuencias

Para las pruebas, el firmware permite motor de 0 a 100 % y servo de 0 a 180°.
El porcentaje es el ciclo de trabajo PWM del motor. El servo conserva la escala
500–2500 µs: 90° corresponde a 1500 µs y 153° a 2200 µs. Este rango nominal
no garantiza que el montaje pueda recorrer sus extremos sin contacto mecánico.
La consola toma los límites de la placa; después del cambio hay que ejecutar
`python banco.py flashear` y volver a abrirla. Los ajustes iniciales siguen siendo
60 % de motor y 153° de freno; `motor 0` detiene el motor. El límite de impulso
continuo es de 60 s.

| Proceso o parámetro | Valor inicial | Fuente efectiva |
|---|---|---|
| Período del CSV | 20 ms, 50 filas/s | Respuesta CONFIG y JSON de la captura |
| Muestras mostradas durante la captura | Separación mínima de 100 ms, aproximadamente 10/s | Reloj de pantalla de PC; conserva las filas originales del CSV |
| Diagnóstico de estabilidad | Cinco lecturas nuevas en ±7 %, separadas al menos 500 ms | Firmware y configuración de ensayo recibida |
| Duración máxima del registro | 60000 ms | Respuesta CONFIG; distinta del tiempo de motor encendido |
| Impulso máximo continuo del motor | 60000 ms | Configuración de motor enviada por la ESP32 |
| Timeout del sensor | 100 ms | Respuesta CONFIG; cero RPM es una inferencia por ausencia de pulsos |
| Cierre automático tras cero RPM | 1000 ms continuos | Consola; envía STOP y espera el cierre del firmware |

La consola presenta más filas durante la captura, pero no imprime las 50 filas por segundo.
Al cerrar muestra una tabla con 20 posiciones distribuidas y añade las filas del máximo,
el cambio de freno, el primer cero y sus antecedentes cuando existan. La tabla muestra
el número de fila, tiempo_ms, freno_deg y velocidad_rpm con tres decimales; el CSV conserva todas.

| Parte del resumen | Cálculo y significado |
|---|---|
| Cantidad y tiempos | Filas recibidas y tiempos de primera y última muestra |
| RPM inicial, final, mínima y media | Valores del CSV; las velocidades no finitas se declaran ausentes |
| Máximo | Valor, instante y fila del pico, aunque no haya aparecido durante el refresco de pantalla |
| Muestreo observado | Media, mínimo y máximo de las diferencias de tiempo entre filas y frecuencia media correspondiente |
| Cambio de freno | Primera fila con la nueva orden; no mide el ángulo físico del servo |
| Pendientes RPM/s | Ajustes por mínimos cuadrados en los 300 ms anteriores y posteriores al único cambio de orden |
| Primer cero | Tiempo del primer 0 RPM posterior al cambio; se informa tanto desde el corte como desde el freno |
| Transporte | Producidas, enviadas, vencimientos perdidos y pulsos rechazados del mensaje de cierre |

## 3.4. Gráfica automática

Al llegar el cierre, la consola cierra CSV y JSON y entrega el análisis a un trabajador
independiente. La recepción serial queda libre para otra captura. El trabajador lee el CSV
cerrado, imprime el resumen, guarda un PNG con el mismo nombre y abre una ventana nativa de Matplotlib,
salvo que se haya indicado la opción para no abrirlo. Al salir se espera el trabajo pendiente.

| Elemento de la figura | Fuente |
|---|---|
| Curva superior | Todas las RPM originales contra tiempo, sin suavizado, interpolación ni cambio de escala |
| Curva inferior | Orden angular del servo como escalones |
| Marca de freno | Cambio de orden encontrado en el CSV |
| Marca de máximo | Pico de RPM con su instante |
| Marca de cero | Primera lectura cero posterior al freno, inferida por el sensor |
| Estado de integridad | JSON asociado: completa, incompleta o sin verificación disponible |

Las lecturas RPM no válidas dejan huecos. Una captura incompleta se rotula como tal;
dibujar sus datos no la convierte en válida. La generación no modifica los bytes del CSV ni del JSON.
Si falta una dependencia o falla la salida del PNG, se conserva el CSV y se muestra el error.

La exportación usa un backend sin interfaz gráfica y acceso serializado a Matplotlib,
siguiendo sus [indicaciones sobre hilos](https://matplotlib.org/stable/faq/howto_faq.html#work-with-threads).
La ventana utiliza [QtAgg con PySide6](https://matplotlib.org/stable/api/backend_qt_api),
lee el mismo CSV y conserva los ejes de velocidad y orden del servo, con las herramientas
de zoom, desplazamiento y guardado de Matplotlib. Se ejecuta en el hilo principal de un
proceso independiente, de modo que la consola continúa recibiendo datos mientras permanece abierta.
Los errores del proceso visor quedan en salidas/visores/<captura>.log. La opción
--sin-abrir-grafica conserva la exportación del PNG sin iniciar la ventana.

## 3.5. Errores y valores efectivos

Los mensajes de error nuevos incluyen los parámetros efectivos de motor, servo y estabilidad.
La consola prioriza los valores del propio error sobre la configuración que tuviera almacenada.
Si no existe un valor informado, lo indica en vez de sustituirlo por un límite supuesto.

| Mensaje o validación | Comportamiento |
|---|---|
| Orden rechazada | Explica el rango de motor y servo informado por la placa |
| ENSAYO inválido | Informa recorrido de servo y espera máxima efectiva |
| Freno no liberado | Indica el ángulo de liberación informado |
| Estabilidad no alcanzada | Indica lecturas, tolerancia y cadencia; no atribuye todo corte al límite de tiempo |
| Límite de impulso | Muestra maximo_impulso_ms del motor; la configuración vigente equivale a 60 s |
| CONFIG aceptado | La respuesta de firmware contiene período, duración y timeout realmente aplicados |
| Tiempos fraccionarios o no finitos | Se rechazan sin convertirlos silenciosamente en otro valor |
| Firmware anterior | Se usa la configuración recibida cuando exista; los datos ausentes se declaran no informados |

## 3.6. Dónde queda cada evidencia

| Evidencia | Carpeta | La genera |
|---|---|---|
| Capturas sueltas de la consola | `datos/<nombre>_m<motor>_f<freno>_NN.csv/.json/.png` | `banco.py consola` |
| Identificación y modelo | `datos/<campaña>/<grupo>/` y `datos/<campaña>/modelo/` | `banco.py pid`, `banco.py modelo` |
| Ensayos de control | `datos/<campaña>/control/` (`PID_`, `LA_`, `Sim_`, con `.serial.txt`) | `banco.py control` |
| Ganancias finales | `datos/<campaña>/control/sintonia.json` | El grupo, tras el estudio de sintonía |
| Predicciones | `<captura>_prediccion.png/.json` junto a la captura | `banco.py predecir` |
| Tablas de resultados | `articulo/generado/resultados.md` (y las tablas del artículo) | `articulo/compilar.sh` |
| Foto del banco para el artículo | `articulo/figuras/` | El grupo |

Las capturas no se editan ni se borran, tampoco las incompletas: el JSON dice por qué no cuentan.
El [escalón histórico de la Tarea 2](../tarea_2/evidencias/banco_anterior/escalon_02.csv), su JSON y
su registro se conservan en las evidencias del banco anterior.

## 3.7. Verificación en la PC

`python banco.py pruebas` compila el núcleo del firmware con gcc y dobles del SDK y corre los
escenarios de `firmware/tests/pruebas_host.c` (ensayo, estabilidad, PID, regiones, perturbación y
antibloqueo) y las pruebas pytest de las herramientas (consola, campañas, métricas, predicción y
regresión contra los datos reales). Las pruebas del visor nativo se saltan si falta PySide6. Ninguna
mueve el hardware: lo que acreditan es el comportamiento del código, no el del montaje.


## 3.8. Organización por lote y conservación de evidencia

Desde el 2 de diciembre, las sesiones nuevas de control se separan con `--lote`.
El lote es una carpeta dentro de la campaña de identificación: comparte su modelo, pero no
reutiliza capturas de otras sesiones. `--nombre` sigue indicando la campaña del modelo;
no se cambia para crear un lote de control.

```text
datos/
├── inventario_organizacion.csv        rutas originales, rutas actuales, tamaño y SHA-256
├── exploracion/<fecha>/              capturas Demo previas a la campaña
├── identificacion_acrilico/           campaña anterior conservada
└── identificacion_acrilico_20_40/
    ├── caida_libre/                  fricción del eje, sin freno
    ├── escalones/                    identificación del freno
    ├── freno_maximo/                 caracterización del límite útil
    ├── validacion/                   datos reservados para validar
    ├── velocidad/, niveles.json      barrido y velocidades seleccionadas
    ├── indice.csv, modelo/           procedencia y modelo vigente
    ├── modelos_anteriores/, descartadas/   trazabilidad histórica
    └── control/
        ├── historico/<fecha>/       humo, sintonia/<variante>, sensibilidad/<caso>, simulaciones
        │   ├── .../incompletos/     intentos fallidos conservados
        │   ├── sin_metadatos/       CSV sin JSON asociado; no cuentan como completos
        │   └── intervencion_manual/  captura intervenida; fuera de la comparación normal
        └── lotes/<lote>/            se crea al guardar el primer ensayo
            ├── sintonia/BASE/, I0/, I4/, D1/, D3/
            ├── comparacion/PID_m35/, LA_m35/, PID_m25/, LA_m25/
            ├── individuales/<etiqueta>/
            ├── mejoras/<etiqueta>/, sensibilidad/<caso>/, simulaciones/<etiqueta>/
            └── sintonia.json        elección final de este lote, cuando exista
```

Cada captura conserva juntos CSV, JSON, PNG y registro serial si existe. El nombre original
no cambia, y los archivos originales no se reescriben. La reorganización movió archivos,
no descartó mediciones; el inventario permite localizar cada ruta anterior y verificar sus bytes.
La captura terminada en `9a301e12` se separó como intervención manual asociada al reporte del
usuario y a la última captura disponible en ese momento; esa asociación debe revisarse si el
usuario identifica otra. Los lectores excluyen carpetas llamadas `intervencion_manual`.

### Nuevo estudio: tres repeticiones por variante

```bash
python banco.py control --lote entrega_20261202 --estudio --repeticiones 3 --listar
python banco.py control --lote entrega_20261202 --estudio --repeticiones 3
```

Son 15 capturas nuevas: BASE, I0, I4, D1 y D3, tres por variante. Cada una pide Enter.
Mantienen motor 35 %, rampa 600 RPM/s, periodo 20 ms y máximo 155°. Se alterna el orden
entre pasadas, sin hacer las tres repeticiones seguidas de una sola variante. Esto permite
observar variación y reduce el efecto del orden, pero no elimina el sesgo ambiental ni garantiza
RPM iniciales equivalentes. Registrar cualquier cambio del montaje durante el lote.

Reanudar con el mismo comando cuenta solo capturas completas de ese lote y perfil.
Un nombre de lote nuevo empieza desde cero. Sin `--lote`, los listados consultan los históricos
y capturas planas antiguas; nunca suman los lotes nuevos. Para consultar el estudio anterior con
su objetivo de dos repeticiones: `python banco.py control --estudio --repeticiones 2 --listar`.
Los comandos antiguos sin lote conservan su salida plana; usar siempre `--lote` en sesiones nuevas.
Una captura individual con ganancias propias se guarda con `--lote` y `--etiqueta`; solo cuenta
en una variante del estudio si coincide todo su perfil, no solamente la etiqueta.

Al elegir las ganancias, crear `control/lotes/entrega_20261202/sintonia.json` con el formato de
§5.5 y las capturas que respaldan la elección. Después ejecutar la comparación:

```bash
python banco.py control --lote entrega_20261202 --final --listar
python banco.py control --lote entrega_20261202 --final
LOTE=entrega_20261202 articulo/compilar.sh
```

El enunciado §2.6 pide tres repeticiones para cada combinación de modo y velocidad:
PID 35 %, LA 35 %, PID 25 %, LA 25 %: 12 capturas compatibles en total. Las tres repeticiones
por variante de sintonía son una decisión adicional del grupo, no esa exigencia del enunciado.
El generador usa solo el lote seleccionado para las tablas. `articulo/compilar.sh` lee
`articulo/lote.txt` por omisión; `LOTE=...` permite sustituirlo. Ejecutar el generador Python
sin `--lote` consulta el histórico por separado.
La figura del primer PID y las macros históricas de diseño siguen usando la evidencia inicial.

### Qué se puede eliminar

| Archivos | Decisión |
|---|---|
| CSV, JSON y `.serial.txt` de cualquier intento | Conservar: mediciones, configuración, integridad y diagnóstico; también los fallidos y la intervención manual |
| `indice.csv`, `niveles.json`, modelo vigente, versiones anteriores y `sintonia.json` | Conservar: procedencia, parámetros y decisiones que respaldan los análisis |
| Campañas antiguas y `descartadas/` | Conservar separadas; no equivalen a basura y no se mezclan con la campaña vigente |
| PNG de capturas | Técnicamente regenerables desde los datos y las herramientas correspondientes; mantenerlos junto a sus capturas para revisión |
| `articulo/generado/` y `articulo.pdf` | Regenerables, pero forman parte de la entrega y se versionan; regenerarlos con el lote correcto antes de entregar |
| `salidas/`, `__pycache__/`, `.pytest_cache/` | Temporales regenerables; se pueden limpiar cuando no haya un proceso usándolos |

No hace falta borrar evidencia para iniciar otro lote. `python banco.py limpiar` elimina solamente
`salidas/`, incluida la compilación del firmware; después habrá que recompilar para flashear.
