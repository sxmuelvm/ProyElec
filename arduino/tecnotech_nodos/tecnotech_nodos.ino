// ============================================================================
// TecnoTech - Firmware de nodos (Arduino UNO) - Monitor Serie: 115200
//
// Arranque del lector IDENTICO al sketch de prueba que funciona (23 dB).
//
// Envia  (Arduino -> aplicacion): READY, UID:..., KEY:..., ENV:T=..;H=..;PWM=.., ERR:...
// Recibe (aplicacion -> Arduino): IDLE (rojo), WAIT (azul), OPEN (verde + puerta 3 s),
//                                 DENY (rojo parpadea), LOCK (rojo rapido), CAPT (azul parpadea)
// ============================================================================
#include <SPI.h>
#include <MFRC522.h>
#include <Servo.h>
#include <Keypad.h>
#include <DHT.h>

// >>> Tipo de sensor: DHT11 (azul) o DHT22 (blanco). Si no lo tienes, no pasa nada. <<<
#define TIPO_DHT DHT11

// ---------------- Pines ----------------
const uint8_t PIN_SENSOR     = 2;
const uint8_t PIN_VENTILADOR = 3;   // PWM
const uint8_t PIN_CERRADURA  = 4;   // servo
const uint8_t PIN_RFID_RST   = 9;
const uint8_t PIN_RFID_SDA   = 10;  // SPI: D11 MOSI, D12 MISO, D13 SCK
const uint8_t PIN_LED_ROJO   = A3;
const uint8_t PIN_LED_VERDE  = A4;
const uint8_t PIN_LED_AZUL   = A5;
const bool LED_ANODO_COMUN = false;

const uint8_t ANGULO_CERRADO = 0;
const uint8_t ANGULO_ABIERTO = 90;

byte PINES_FILAS[4]    = {5, 6, 7, 8};
byte PINES_COLUMNAS[3] = {A0, A1, A2};
char TECLAS[4][3] = {
  {'1', '2', '3'},
  {'4', '5', '6'},
  {'7', '8', '9'},
  {'*', '0', '#'}
};

MFRC522 lector(PIN_RFID_SDA, PIN_RFID_RST);
Keypad  teclado = Keypad(makeKeymap(TECLAS), PINES_FILAS, PINES_COLUMNAS, 4, 3);
DHT     sensor(PIN_SENSOR, TIPO_DHT);
Servo   cerradura;

// ---------------- Estado ----------------
enum Estado { REPOSO, ESPERANDO };
Estado estado = REPOSO;

char animacion = 0;              // 0=ninguna, 'O'=open, 'D'=deny, 'L'=lock, 'C'=capt
unsigned long inicioAnim = 0;

char ultimaTarjeta[15] = "";
unsigned long horaUltimaTarjeta = 0;
unsigned long ultimoDht = 0;
unsigned long ultimaRevisionRfid = 0;

char mensaje[16];
uint8_t largoMensaje = 0;

bool ventiladorEncendido = false;
uint8_t pwmVentilador = 0;

// ---------------- LED ----------------
void colorLed(bool r, bool g, bool b) {
  uint8_t on  = LED_ANODO_COMUN ? LOW : HIGH;
  uint8_t off = LED_ANODO_COMUN ? HIGH : LOW;
  digitalWrite(PIN_LED_ROJO,  r ? on : off);
  digitalWrite(PIN_LED_VERDE, g ? on : off);
  digitalWrite(PIN_LED_AZUL,  b ? on : off);
}

void mostrarEstado() {
  if (estado == ESPERANDO) colorLed(false, false, true);  // azul
  else                     colorLed(true, false, false);  // rojo
}

// ---------------- RFID (arranque igual al que funciona) ----------------
void iniciarRfid() {
  pinMode(PIN_RFID_RST, OUTPUT);
  digitalWrite(PIN_RFID_RST, LOW);
  delay(10);
  digitalWrite(PIN_RFID_RST, HIGH);
  delay(50);
  SPI.begin();
  delay(20);
  lector.PCD_Init();
  delay(30);
  lector.PCD_AntennaOn();
  lector.PCD_SetAntennaGain(MFRC522::RxGain_23dB);
}

// ---------------- Cerradura ----------------
void abrirPuerta()  { cerradura.write(ANGULO_ABIERTO); }
void cerrarPuerta() { cerradura.write(ANGULO_CERRADO); }

// ---------------- setup ----------------
void setup() {
  Serial.begin(115200);
  delay(150);

  pinMode(PIN_LED_ROJO, OUTPUT);
  pinMode(PIN_LED_VERDE, OUTPUT);
  pinMode(PIN_LED_AZUL, OUTPUT);
  pinMode(PIN_VENTILADOR, OUTPUT);
  analogWrite(PIN_VENTILADOR, 0);

  cerradura.attach(PIN_CERRADURA);
  cerrarPuerta();

  sensor.begin();
  teclado.setDebounceTime(30);

  iniciarRfid();

  // Saludo: prueba rapida del LED
  colorLed(true, false, false);  delay(200);
  colorLed(false, true, false);  delay(200);
  colorLed(false, false, true);  delay(200);
  mostrarEstado();

  Serial.println(F("READY"));
}

// ---------------- loop ----------------
void loop() {
  atenderServidor();
  revisarTarjeta();
  revisarTeclado();
  revisarAmbiente();
  vigilarRfid();
  avanzarAnimacion();
}

// ---------------- comandos entrantes ----------------
void atenderServidor() {
  while (Serial.available() > 0) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      mensaje[largoMensaje] = '\0';
      if (largoMensaje > 0) obedecer(mensaje);
      largoMensaje = 0;
    } else if (largoMensaje < sizeof(mensaje) - 1) {
      mensaje[largoMensaje++] = c;
    } else {
      largoMensaje = 0;
    }
  }
}

void obedecer(const char *orden) {
  if      (strcmp(orden, "IDLE") == 0) { estado = REPOSO;    animacion = 0; mostrarEstado(); }
  else if (strcmp(orden, "WAIT") == 0) { estado = ESPERANDO; animacion = 0; mostrarEstado(); }
  else if (strcmp(orden, "OPEN") == 0) { animacion = 'O'; inicioAnim = millis(); colorLed(false, true, false); abrirPuerta(); }
  else if (strcmp(orden, "DENY") == 0) { animacion = 'D'; inicioAnim = millis(); }
  else if (strcmp(orden, "LOCK") == 0) { animacion = 'L'; inicioAnim = millis(); }
  else if (strcmp(orden, "CAPT") == 0) { animacion = 'C'; inicioAnim = millis(); }
}

// ---------------- animaciones ----------------
bool parpadeo(unsigned long t, unsigned long periodo) { return (t / periodo) % 2 == 0; }

void avanzarAnimacion() {
  if (animacion == 0) return;
  unsigned long t = millis() - inicioAnim;
  unsigned long dur = 0;
  switch (animacion) {
    case 'O': dur = 3000; break;
    case 'D': dur = 1000; break;
    case 'L': dur = 3000; break;
    case 'C': dur = 800;  break;
  }
  if (t >= dur) {
    if (animacion == 'O') cerrarPuerta();
    animacion = 0;
    mostrarEstado();
    return;
  }
  switch (animacion) {
    case 'D': colorLed(parpadeo(t, 125), false, false); break;
    case 'L': colorLed(parpadeo(t, 60),  false, false); break;
    case 'C': colorLed(false, false, parpadeo(t, 200)); break;
    // 'O' se queda en verde fijo
  }
}

// ---------------- tarjeta ----------------
void revisarTarjeta() {
  if (!lector.PICC_IsNewCardPresent() || !lector.PICC_ReadCardSerial()) return;

  char uid[15] = "";
  uint8_t n = min(lector.uid.size, (byte)7);
  for (uint8_t i = 0; i < n; i++) {
    sprintf(uid + i * 2, "%02X", lector.uid.uidByte[i]);
  }
  lector.PICC_HaltA();
  lector.PCD_StopCrypto1();

  // Ignora la misma tarjeta si pasa dos veces en menos de 2 s
  if (strcmp(uid, ultimaTarjeta) == 0 && millis() - horaUltimaTarjeta < 2000) return;
  strcpy(ultimaTarjeta, uid);
  horaUltimaTarjeta = millis();

  Serial.print(F("UID:"));
  Serial.println(uid);
}

// Reinicia el RC522 si deja de responder
void vigilarRfid() {
  if (millis() - ultimaRevisionRfid < 10000) return;
  ultimaRevisionRfid = millis();
  byte v = lector.PCD_ReadRegister(MFRC522::VersionReg);
  if (v == 0x00 || v == 0xFF) {
    Serial.println(F("ERR:RC522 sin respuesta, reiniciando"));
    iniciarRfid();
  }
}

// ---------------- teclado ----------------
void revisarTeclado() {
  char t = teclado.getKey();
  if (t) {
    Serial.print(F("KEY:"));
    Serial.println(t);
  }
}

// ---------------- ambiente ----------------
void revisarAmbiente() {
  if (millis() - ultimoDht < 2500) return;   // el DHT necesita 2 s entre lecturas
  ultimoDht = millis();

  float h  = sensor.readHumidity();
  float tc = sensor.readTemperature();
  if (isnan(h) || isnan(tc)) return;         // sin sensor: no enviamos datos falsos

  // Control simple del ventilador (encendido 24 C, apagado 23 C, 100% a 32 C)
  if (!ventiladorEncendido && tc >= 24.0) ventiladorEncendido = true;
  if (ventiladorEncendido && tc < 23.0)   ventiladorEncendido = false;

  if      (!ventiladorEncendido) pwmVentilador = 0;
  else if (tc >= 32.0)           pwmVentilador = 255;
  else if (tc <= 24.0)           pwmVentilador = 90;
  else                           pwmVentilador = (uint8_t)(90.0 + (tc - 24.0) / 8.0 * 165.0);
  analogWrite(PIN_VENTILADOR, pwmVentilador);

  char bt[8], bh[8];
  dtostrf(tc, 1, 1, bt);
  dtostrf(h, 1, 1, bh);
  Serial.print(F("ENV:T="));
  Serial.print(bt);
  Serial.print(F(";H="));
  Serial.print(bh);
  Serial.print(F(";PWM="));
  Serial.println(pwmVentilador);
}