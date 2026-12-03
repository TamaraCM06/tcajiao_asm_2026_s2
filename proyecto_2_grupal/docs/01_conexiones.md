# 1. Conexiones

Si se cambia un cable, cambiarlo también en `firmware/sdkconfig.defaults`.

| Componente | Modelo | Qué hace | Conexión al ESP32 |
|---|---|---|---|
| Microcontrolador | ESP32 DevKitC, 38 pines (ESP32-WROOM-32) | Mide, decide y registra; se comunica con la PC | USB a la PC: alimentación y serie a 115200 |
| Sensor de velocidad | LM393 Motor Speed Measuring Sensor Module | Horquilla óptica: da un pulso cada vez que pasa una ranura del disco | DO → **GPIO27**, VCC → **3V3** (no a 5 V), GND |
| Disco | Acrílico, diseño nominal de 120 mm de diámetro y 1,5 mm de espesor; 20 muescas | Gira con el motor; cinta negra en la zona de las muescas permite obtener contraste óptico | — |
| Freno | Servo MG90S con pastilla de esponja | El ángulo del brazo fija cuánto aprieta la pastilla contra una cara maciza del disco | Señal → **GPIO18** (PWM 50 Hz) |
| Fuente del servo | 5 V, 1 A o más | Alimenta el MG90S; el 5 V del USB no alcanza al frenar | GND común |
| Puente H | L298N | Entrega al motor la potencia de su fuente según el PWM | ENA → **GPIO25** (PWM 1 kHz, sin jumper), IN1/IN2 → **GPIO26**/**GPIO33** (sentido), GND común |
| Motor | 12VDC Miniature Motor (AD3330) | Acelera el disco antes de cada ensayo | A través del L298N (OUT1/OUT2) |
| Fuente del motor | 12 V | Alimenta el motor a través del L298N (+12V/GND) | GND común |

Todos los GND van unidos. Si el motor gira al revés, intercambiar OUT1 y OUT2.

![Conexiones del ESP32](conexiones_esp32.svg)


## Fotografías del montaje

Fotos aportadas por el grupo; originales conservados sin modificar.

![Vista general del banco y la electrónica](../articulo/figuras/maqueta_general.jpeg)

![Detalle del disco, el servo y la pastilla de freno](../articulo/figuras/maqueta_freno.jpeg)

## Materiales y configuración mecánica

Contexto aportado por el grupo el 3 de diciembre de 2026. El disco se describe como acrílico;
120 mm de diámetro y 1,5 mm de espesor son dimensiones nominales del diseño de corte, no una
medición de precisión del conjunto final. Conserva 20 muescas y se añadió cinta negra en la zona
que atraviesa la horquilla para obtener alternancia óptica. El sensor del banco vigente es el
LM393 de horquilla; el FC-51 se evaluó como prueba local y no es el sensor de esta campaña.

El disco está fijado con silicón a una rueda intermedia AD48496, tipo 410, solidaria al eje del
motor; el grupo confirma que el conjunto queda bien fijado. Se mantuvo este acople directo para
simplificar la construcción. En la cara opuesta hay un disco auxiliar de MDF que sirve como
contrapeso para reducir el tambaleo, sin cuantificar su efecto sobre las vibraciones.
La base y los soportes son de MDF de 3 mm, con pestañas y ranuras encastrables y refuerzo de
silicón. No se incorporaron un eje independiente ni rodamientos externos.

El disco inicial de MDF de 3 mm se sustituyó por uno más delgado para facilitar el paso por
la horquilla. La pastilla prevista de goma se sustituyó por esponja, fijada al brazo del MG90S;
actúa sobre una cara maciza para evitar el contacto discontinuo del borde ranurado. Sus
dimensiones, las del contrapeso y su masa no se midieron. Tampoco se dispone de ensayos de
balance o resistencia de la fijación; estos datos no se usaron para asignar inercia o fricción.

## Protecciones documentadas y límites

La fijación con silicón y el contrapeso quedan documentados con la confirmación del grupo.
No se reportan protecciones eléctricas adicionales y no se ha documentado una guarda física.
Las fotos muestran la disposición, pero no verifican tensiones ni capacidad de las fuentes.
La tabla eléctrica anterior describe las conexiones y alimentación previstas.

El firmware corta el impulso del motor a los 60 s, lo desactiva antes de frenar y libera el
servo ante fallas de adquisición o control. `banco.py control` admite motor mayor que 0 y hasta
40 % de PWM, y el ángulo hasta el máximo del modelo; la campaña de identificación usó 20–40 %.
El grupo reporta lectura irregular
del sensor por encima de ese rango; 40 % es ciclo de trabajo, no un porcentaje de RPM ni de
potencia mecánica. Las órdenes manuales conservan 0–100 % de PWM en la configuración del firmware.
Estas medidas de software no sustituyen las protecciones físicas del banco exigidas
para la demostración del enunciado.
