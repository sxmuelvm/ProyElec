/*
  TecnoTech Ecuador · Smart Data Center
  Firmware del Arduino UNO: nodo A (ambiente) + nodo B (control de acceso).

  Se comunica con la aplicación Flask por USB (115200 baudios, una línea por mensaje):

    Arduino -> aplicación                     Aplicación -> Arduino
      READY                    al arrancar      IDLE  reposo: LED rojo fijo
      ENV:T=27.4;H=61.2;PWM=180  cada 2,5 s     WAIT  esperando código: LED azul fijo
      UID:A1B2C3D4             tarjeta leída    OPEN  LED verde + servo abierto 3 s
      KEY:5 | KEY:* | KEY:#    tecla pulsada    DENY  LED rojo intermitente 1 s
      ERR:<texto>              falla de sensor  LOCK  LED rojo intermitente rápido 3 s
                                                CAPT  LED azul parpadea 2 veces

  IDLE y WAIT fijan el estado base; OPEN, DENY, LOCK y CAPT son animaciones que vuelven
  al estado base al terminar. Toda la lógica de seguridad (quién entra, códigos TOTP,
  bloqueos) está en el servidor: el Arduino solo lee, informa y obedece.

  Conexiones (18 pines):
    D2        DHT22 DATA (resistencia de 10 kΩ a 5 V si el módulo no la trae)
    D3        compuerta del MOSFET IRLZ44N del ventilador (PWM, Timer2)
    D4        señal del servo SG90
    D5..D8    filas F1..F4 del teclado matricial
    A0..A2    columnas C1..C3 del teclado (C4 —A, B, C, D— no se conecta)
    D9        RC522 RST          D10  RC522 SDA (SS)
    D11       RC522 MOSI         D12  RC522 MISO        D13  RC522 SCK
    A3,A4,A5  LED RGB rojo, verde, azul (con resistencias de 220 Ω)
    RC522 a 3,3 V (¡no a 5 V!). GND común entre Arduino, fuente de 12 V y MOSFET.

  Bibliotecas (Arduino IDE > Herramientas > Administrar bibliotecas):
    MFRC522 (GithubCommunity / miguelbalboa), Keypad (Mark Stanley, Alexander Brevig),
    DHT sensor library (Adafruit) + Adafruit Unified Sensor, Servo (ya incluida).
*/
#include <SPI.h>
#include <MFRC522.h>
#include <Servo.h>
#include <Keypad.h>
#include <DHT.h>

// ------------------------------------------------------------------ pines
const uint8_t PIN_DHT = 2;
const uint8_t PIN_VENTILADOR = 3;
const uint8_t PIN_SERVO = 4;
const uint8_t PIN_RC522_RST = 9;
const uint8_t PIN_RC522_SS = 10;
const uint8_t PIN_LED_R = A3;
const uint8_t PIN_LED_G = A4;
const uint8_t PIN_LED_B = A5;

// ------------------------------------------------------------------ ajustes
const bool LED_ANODO_COMUN = false;     // true si el pin largo del LED va a 5 V
const uint8_t SERVO_CERRADO = 0;        // grados
const uint8_t SERVO_ABIERTO = 90;
const unsigned long PUERTA_ABIERTA_MS = 3000;

const unsigned long PERIODO_DHT_MS = 2500;   // el DHT22 necesita al menos 2 s entre lecturas
const uint8_t MUESTRAS_PROMEDIO = 4;         // promedio móvil de 4 lecturas (10 s)
const float OFFSET_TEMPERATURA = 0.0;        // calibración contra un termómetro de referencia
const float OFFSET_HUMEDAD = 0.0;
const uint8_t FALLOS_DHT_MAX = 3;            // tras 3 fallos seguidos: ERR y ventilador al 100 %

// Ley de control del ventilador:
//   < 23 °C apagado · se enciende al llegar a 24 °C (histéresis de 1 °C)
//   24..32 °C lineal de PWM_MINIMO a 255 · >= 32 °C al 100 %
const float T_ENCENDIDO = 24.0;
const float T_APAGADO = 23.0;
const float T_MAXIMO = 32.0;
const uint8_t PWM_MINIMO = 90;               // ≈35 %: por debajo el ventilador no gira
const unsigned long ARRANQUE_MS = 300;       // pulso al 100 % para vencer la inercia

const unsigned long MISMA_TARJETA_MS = 2000; // evita enviar la misma tarjeta repetida
const unsigned long REVISION_RC522_MS = 10000;

// ------------------------------------------------------------------ teclado 4x3
const byte FILAS = 4;
const byte COLUMNAS = 3;
char teclas[FILAS][COLUMNAS] = {
  {'1', '2', '3'},
  {'4', '5', '6'},
  {'7', '8', '9'},
  {'*', '0', '#'}
};
byte pinesFilas[FILAS] = {5, 6, 7, 8};
byte pinesColumnas[COLUMNAS] = {A0, A1, A2};

// ------------------------------------------------------------------ objetos
MFRC522 lector(PIN_RC522_SS, PIN_RC522_RST);
Keypad teclado = Keypad(makeKeymap(teclas), pinesFilas, pinesColumnas, FILAS, COLUMNAS);
DHT dht(PIN_DHT, DHT22);
Servo cerradura;

// ------------------------------------------------------------------ estado
enum Base { BASE_IDLE, BASE_WAIT };
enum Animacion { ANIM_NINGUNA, ANIM_OPEN, ANIM_DENY, ANIM_LOCK, ANIM_CAPT };

Base estadoBase = BASE_IDLE;
Animacion animacion = ANIM_NINGUNA;
unsigned long inicioAnimacion = 0;

float muestrasT[MUESTRAS_PROMEDIO];
float muestrasH[MUESTRAS_PROMEDIO];
uint8_t cantidadMuestras = 0;
uint8_t indiceMuestra = 0;
uint8_t fallosDht = 0;
unsigned long ultimaLecturaDht = 0;

bool ventiladorEncendido = false;
uint8_t pwmObjetivo = 0;
unsigned long arranqueHasta = 0;

char ultimaTarjeta[15] = "";
unsigned long horaUltimaTarjeta = 0;
unsigned long ultimaRevisionRc522 = 0;

char bufer[20];
uint8_t largoBufer = 0;

// ------------------------------------------------------------------ LED RGB
void led(bool r, bool g, bool b) {
  digitalWrite(PIN_LED_R, (r != LED_ANODO_COMUN) ? HIGH : LOW);
  digitalWrite(PIN_LED_G, (g != LED_ANODO_COMUN) ? HIGH : LOW);
  digitalWrite(PIN_LED_B, (b != LED_ANODO_COMUN) ? HIGH : LOW);
}

void ledBase() {
  if (estadoBase == BASE_WAIT) led(false, false, true);
  else led(true, false, false);
}

// ------------------------------------------------------------------ animaciones (sin delay)
void iniciarAnimacion(Animacion a) {
  animacion = a;
  inicioAnimacion = millis();
  if (a == ANIM_OPEN) {
    led(false, true, false);
    cerradura.write(SERVO_ABIERTO);
  }
}

void terminarAnimacion() {
  if (animacion == ANIM_OPEN) cerradura.write(SERVO_CERRADO);
  animacion = ANIM_NINGUNA;
  ledBase();
}

void actualizarAnimacion() {
  if (animacion == ANIM_NINGUNA) return;
  unsigned long t = millis() - inicioAnimacion;
  switch (animacion) {
    case ANIM_OPEN:
      if (t >= PUERTA_ABIERTA_MS) terminarAnimacion();
      break;
    case ANIM_DENY:                                  // 1 s, cambia cada 125 ms
      if (t >= 1000) terminarAnimacion();
      else led((t / 125) % 2 == 0, false, false);
      break;
    case ANIM_LOCK:                                  // 3 s, cambia cada 60 ms
      if (t >= 3000) terminarAnimacion();
      else led((t / 60) % 2 == 0, false, false);
      break;
    case ANIM_CAPT:                                  // 2 destellos azules
      if (t >= 800) terminarAnimacion();
      else led(false, false, (t / 200) % 2 == 0);
      break;
    default:
      break;
  }
}

// ------------------------------------------------------------------ órdenes de la aplicación
void procesarOrden(const char *orden) {
  if (strcmp(orden, "IDLE") == 0) {
    estadoBase = BASE_IDLE;
    if (animacion == ANIM_NINGUNA) ledBase();
  } else if (strcmp(orden, "WAIT") == 0) {
    estadoBase = BASE_WAIT;
    if (animacion == ANIM_NINGUNA) ledBase();
  } else if (strcmp(orden, "OPEN") == 0) {
    iniciarAnimacion(ANIM_OPEN);
  } else if (strcmp(orden, "DENY") == 0) {
    if (animacion == ANIM_OPEN) cerradura.write(SERVO_CERRADO);
    iniciarAnimacion(ANIM_DENY);
  } else if (strcmp(orden, "LOCK") == 0) {
    if (animacion == ANIM_OPEN) cerradura.write(SERVO_CERRADO);
    iniciarAnimacion(ANIM_LOCK);
  } else if (strcmp(orden, "CAPT") == 0) {
    iniciarAnimacion(ANIM_CAPT);
  }
  // Cualquier otra cosa se ignora: el Arduino nunca abre la puerta por su cuenta.
}

void leerSerie() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      bufer[largoBufer] = '\0';
      if (largoBufer > 0) procesarOrden(bufer);
      largoBufer = 0;
    } else if (largoBufer < sizeof(bufer) - 1) {
      bufer[largoBufer++] = c;
    } else {
      largoBufer = 0;                                // línea demasiado larga: se descarta
    }
  }
}

// ------------------------------------------------------------------ nodo A: ambiente
uint8_t calcularPwm(float t) {
  if (ventiladorEncendido && t < T_APAGADO) ventiladorEncendido = false;
  else if (!ventiladorEncendido && t >= T_ENCENDIDO) ventiladorEncendido = true;
  if (!ventiladorEncendido) return 0;
  if (t >= T_MAXIMO) return 255;
  if (t <= T_ENCENDIDO) return PWM_MINIMO;
  return (uint8_t)(PWM_MINIMO + (t - T_ENCENDIDO) * (255 - PWM_MINIMO) / (T_MAXIMO - T_ENCENDIDO));
}

void aplicarVentilador(uint8_t pwm) {
  if (pwm > 0 && pwmObjetivo == 0) arranqueHasta = millis() + ARRANQUE_MS;  // venía apagado
  pwmObjetivo = pwm;
}

void actualizarVentilador() {
  if (pwmObjetivo > 0 && (long)(arranqueHasta - millis()) > 0) analogWrite(PIN_VENTILADOR, 255);
  else analogWrite(PIN_VENTILADOR, pwmObjetivo);
}

void leerAmbiente() {
  if (millis() - ultimaLecturaDht < PERIODO_DHT_MS) return;
  ultimaLecturaDht = millis();

  float h = dht.readHumidity();
  float t = dht.readTemperature();
  if (isnan(h) || isnan(t)) {
    if (fallosDht < 255) fallosDht++;
    if (fallosDht == FALLOS_DHT_MAX) {
      Serial.println(F("ERR:DHT22 sin respuesta, ventilador al 100%"));
      ventiladorEncendido = true;
      aplicarVentilador(255);                        // modo seguro
    }
    return;
  }
  fallosDht = 0;

  muestrasT[indiceMuestra] = t + OFFSET_TEMPERATURA;
  muestrasH[indiceMuestra] = h + OFFSET_HUMEDAD;
  indiceMuestra = (indiceMuestra + 1) % MUESTRAS_PROMEDIO;
  if (cantidadMuestras < MUESTRAS_PROMEDIO) cantidadMuestras++;

  float sumaT = 0, sumaH = 0;
  for (uint8_t i = 0; i < cantidadMuestras; i++) {
    sumaT += muestrasT[i];
    sumaH += muestrasH[i];
  }
  float tProm = sumaT / cantidadMuestras;
  float hProm = constrain(sumaH / cantidadMuestras, 0.0, 100.0);

  uint8_t pwm = calcularPwm(tProm);
  aplicarVentilador(pwm);

  char textoT[8], textoH[8];
  dtostrf(tProm, 1, 1, textoT);
  dtostrf(hProm, 1, 1, textoH);
  Serial.print(F("ENV:T="));
  Serial.print(textoT);
  Serial.print(F(";H="));
  Serial.print(textoH);
  Serial.print(F(";PWM="));
  Serial.println(pwm);
}

// ------------------------------------------------------------------ nodo B: tarjeta y teclado
void leerTarjeta() {
  if (!lector.PICC_IsNewCardPresent() || !lector.PICC_ReadCardSerial()) return;

  char uid[15];
  uint8_t n = min(lector.uid.size, (byte)7);         // 4 bytes (8 hex) o 7 bytes (14 hex)
  for (uint8_t i = 0; i < n; i++) sprintf(uid + i * 2, "%02X", lector.uid.uidByte[i]);
  uid[n * 2] = '\0';
  lector.PICC_HaltA();
  lector.PCD_StopCrypto1();

  if (strcmp(uid, ultimaTarjeta) == 0 && millis() - horaUltimaTarjeta < MISMA_TARJETA_MS) return;
  strcpy(ultimaTarjeta, uid);
  horaUltimaTarjeta = millis();
  Serial.print(F("UID:"));
  Serial.println(uid);
}

void revisarLector() {
  // El RC522 a veces se "cuelga" por ruido en la alimentación: se reinicia si no responde.
  if (millis() - ultimaRevisionRc522 < REVISION_RC522_MS) return;
  ultimaRevisionRc522 = millis();
  byte version = lector.PCD_ReadRegister(MFRC522::VersionReg);
  if (version == 0x00 || version == 0xFF) {
    Serial.println(F("ERR:RC522 sin respuesta, reiniciando"));
    lector.PCD_Init();
  }
}

void leerTeclado() {
  char tecla = teclado.getKey();
  if (tecla) {
    Serial.print(F("KEY:"));
    Serial.println(tecla);
  }
}

// ------------------------------------------------------------------ programa
void setup() {
  pinMode(PIN_LED_R, OUTPUT);
  pinMode(PIN_LED_G, OUTPUT);
  pinMode(PIN_LED_B, OUTPUT);
  pinMode(PIN_VENTILADOR, OUTPUT);
  analogWrite(PIN_VENTILADOR, 0);
  ledBase();

  Serial.begin(115200);
  SPI.begin();
  lector.PCD_Init();
  dht.begin();
  cerradura.attach(PIN_SERVO);
  cerradura.write(SERVO_CERRADO);
  teclado.setDebounceTime(30);

  delay(500);                                        // deja estabilizar el RC522 y el DHT22
  Serial.println(F("READY"));
}

void loop() {
  leerSerie();
  leerTarjeta();
  leerTeclado();
  leerAmbiente();
  revisarLector();
  actualizarVentilador();
  actualizarAnimacion();
}
