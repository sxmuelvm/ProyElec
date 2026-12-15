// TecnoTech · Smart Data Center
// Nodo A: temperatura, humedad y ventilador.
// Nodo B: tarjeta RFID, teclado, cerradura (servo) y LED RGB.
//
// El Arduino solo lee y obedece; la aplicación decide quién entra.
//
// Envía:   READY, ENV:T=..;H=..;PWM=.., UID:..., KEY:..., ERR:...
// Recibe:  IDLE (rojo), WAIT (azul), OPEN (verde + puerta 3 s),
//          DENY (rojo parpadea), LOCK (rojo rápido), CAPT (azul parpadea)

#include <SPI.h>
#include <MFRC522.h>
#include <Servo.h>
#include <Keypad.h>
#include <DHT.h>

// ---------------- Pines ----------------
const uint8_t PIN_SENSOR     = 2;
const uint8_t PIN_VENTILADOR = 3;   // PWM
const uint8_t PIN_CERRADURA  = 4;
const uint8_t PIN_RFID_RST   = 9;
const uint8_t PIN_RFID_SDA   = 10;  // SPI usa además D11, D12 y D13
const uint8_t PIN_LED_ROJO   = A3;
const uint8_t PIN_LED_VERDE  = A4;
const uint8_t PIN_LED_AZUL   = A5;

byte PINES_FILAS[4]    = {5, 6, 7, 8};
byte PINES_COLUMNAS[3] = {A0, A1, A2};

// ---------------- Ajustes ----------------
const bool LED_ANODO_COMUN = false;

const uint8_t ANGULO_CERRADO = 0;
const uint8_t ANGULO_ABIERTO = 90;

const unsigned long DURACION_OPEN = 3000;
const unsigned long DURACION_DENY = 1000, PARPADEO_DENY = 125;
const unsigned long DURACION_LOCK = 3000, PARPADEO_LOCK = 60;
const unsigned long DURACION_CAPT = 800,  PARPADEO_CAPT = 200;

const unsigned long CADA_CUANTO_MEDIR = 2500;  // el DHT22 necesita 2 s entre lecturas
const uint8_t MUESTRAS = 4;                    // promedio de las últimas 4
const float CORRECCION_TEMP = 0.0;
const float CORRECCION_HUM  = 0.0;
const uint8_t FALLOS_PERMITIDOS = 3;

const float T_ENCENDER = 24.0;
const float T_APAGAR   = 23.0;                 // 1 °C de margen para que no titile
const float T_MAXIMA   = 32.0;
const uint8_t VELOCIDAD_MINIMA = 90;           // ~35 %, menos no gira
const uint8_t VELOCIDAD_MAXIMA = 255;
const unsigned long EMPUJON_ARRANQUE = 300;

const unsigned long IGNORAR_MISMA_TARJETA = 2000;
const unsigned long REVISAR_RFID_CADA = 10000;

// ---------------- Teclado 4x3 ----------------
char TECLAS[4][3] = {
  {'1', '2', '3'},
  {'4', '5', '6'},
  {'7', '8', '9'},
  {'*', '0', '#'}
};

// ---------------- Componentes ----------------
MFRC522 lectorRfid(PIN_RFID_SDA, PIN_RFID_RST);
Keypad  teclado = Keypad(makeKeymap(TECLAS), PINES_FILAS, PINES_COLUMNAS, 4, 3);
DHT     sensor(PIN_SENSOR, DHT22);
Servo   cerradura;

// ---------------- Estado ----------------
enum EstadoBase { REPOSO, ESPERANDO_CODIGO };
enum Animacion  { NINGUNA, PUERTA_ABIERTA, ACCESO_NEGADO, TARJETA_BLOQUEADA, TARJETA_CAPTURADA };

EstadoBase estadoBase = REPOSO;
Animacion  animacion  = NINGUNA;
unsigned long inicioAnimacion = 0;

float temperaturas[MUESTRAS];
float humedades[MUESTRAS];
uint8_t muestrasGuardadas = 0;
uint8_t posicionMuestra = 0;
uint8_t fallosSeguidos = 0;
unsigned long ultimaMedicion = 0;

bool ventiladorEncendido = false;
uint8_t velocidadVentilador = 0;
unsigned long inicioEmpujon = 0;

char ultimaTarjeta[15] = "";
unsigned long horaUltimaTarjeta = 0;
unsigned long ultimaRevisionRfid = 0;

char mensaje[20];
uint8_t largoMensaje = 0;


// ================= Programa principal =================
void setup() {
  prepararPines();
  Serial.begin(115200);
  prepararLectorRfid();
  sensor.begin();
  prepararCerradura();
  teclado.setDebounceTime(30);
  saludoDeBienvenida();
  Serial.println(F("READY"));
}

void loop() {
  atenderAlServidor();
  revisarTarjeta();
  revisarTeclado();
  revisarAmbiente();
  vigilarLectorRfid();
  moverVentilador();
  avanzarAnimacion();
}


// ================= Preparación =================
void prepararPines() {
  pinMode(PIN_LED_ROJO, OUTPUT);
  pinMode(PIN_LED_VERDE, OUTPUT);
  pinMode(PIN_LED_AZUL, OUTPUT);
  pinMode(PIN_VENTILADOR, OUTPUT);
  analogWrite(PIN_VENTILADOR, 0);
}

void prepararLectorRfid() {
  SPI.begin();
  lectorRfid.PCD_Init();
}

void prepararCerradura() {
  cerradura.attach(PIN_CERRADURA);
  cerrarPuerta();
}

// Rojo, verde y azul al encender: prueba rápida del LED.
void saludoDeBienvenida() {
  encenderLed(true, false, false);  delay(200);
  encenderLed(false, true, false);  delay(200);
  encenderLed(false, false, true);  delay(200);
  mostrarEstadoBase();
}


// ================= LED RGB =================
void encenderLed(bool rojo, bool verde, bool azul) {
  digitalWrite(PIN_LED_ROJO,  nivelLed(rojo));
  digitalWrite(PIN_LED_VERDE, nivelLed(verde));
  digitalWrite(PIN_LED_AZUL,  nivelLed(azul));
}

// En ánodo común la lógica se invierte.
uint8_t nivelLed(bool encendido) {
  if (LED_ANODO_COMUN) return encendido ? LOW : HIGH;
  return encendido ? HIGH : LOW;
}

void mostrarEstadoBase() {
  if (estadoBase == ESPERANDO_CODIGO) encenderLed(false, false, true);
  else                                encenderLed(true, false, false);
}


// ================= Cerradura =================
void abrirPuerta()  { cerradura.write(ANGULO_ABIERTO); }
void cerrarPuerta() { cerradura.write(ANGULO_CERRADO); }


// ================= Animaciones =================
void empezarAnimacion(Animacion nueva) {
  if (animacion == PUERTA_ABIERTA && nueva != PUERTA_ABIERTA) cerrarPuerta();
  animacion = nueva;
  inicioAnimacion = millis();
  if (nueva == PUERTA_ABIERTA) {
    encenderLed(false, true, false);
    abrirPuerta();
  }
}

void terminarAnimacion() {
  if (animacion == PUERTA_ABIERTA) cerrarPuerta();
  animacion = NINGUNA;
  mostrarEstadoBase();
}

void avanzarAnimacion() {
  if (animacion == NINGUNA) return;
  unsigned long pasado = millis() - inicioAnimacion;

  if (pasado >= duracionDe(animacion)) {
    terminarAnimacion();
    return;
  }
  switch (animacion) {
    case ACCESO_NEGADO:     encenderLed(parpadeo(pasado, PARPADEO_DENY), false, false); break;
    case TARJETA_BLOQUEADA: encenderLed(parpadeo(pasado, PARPADEO_LOCK), false, false); break;
    case TARJETA_CAPTURADA: encenderLed(false, false, parpadeo(pasado, PARPADEO_CAPT)); break;
    default: break;
  }
}

unsigned long duracionDe(Animacion cual) {
  switch (cual) {
    case PUERTA_ABIERTA:    return DURACION_OPEN;
    case ACCESO_NEGADO:     return DURACION_DENY;
    case TARJETA_BLOQUEADA: return DURACION_LOCK;
    case TARJETA_CAPTURADA: return DURACION_CAPT;
    default:                return 0;
  }
}

bool parpadeo(unsigned long pasado, unsigned long periodo) {
  return (pasado / periodo) % 2 == 0;
}


// ================= Comunicación con la aplicación =================
void atenderAlServidor() {
  while (Serial.available() > 0) {
    if (llegoLineaCompleta((char)Serial.read())) {
      obedecer(mensaje);
    }
  }
}

// Junta letras hasta el salto de línea.
bool llegoLineaCompleta(char letra) {
  if (letra == '\r') return false;
  if (letra == '\n') {
    mensaje[largoMensaje] = '\0';
    bool hayAlgo = largoMensaje > 0;
    largoMensaje = 0;
    return hayAlgo;
  }
  if (largoMensaje < sizeof(mensaje) - 1) mensaje[largoMensaje++] = letra;
  else largoMensaje = 0;  // demasiado largo: se descarta
  return false;
}

// Solo un OPEN exacto abre la puerta; lo demás se ignora.
void obedecer(const char *orden) {
  if      (es(orden, "IDLE")) cambiarEstadoBase(REPOSO);
  else if (es(orden, "WAIT")) cambiarEstadoBase(ESPERANDO_CODIGO);
  else if (es(orden, "OPEN")) empezarAnimacion(PUERTA_ABIERTA);
  else if (es(orden, "DENY")) empezarAnimacion(ACCESO_NEGADO);
  else if (es(orden, "LOCK")) empezarAnimacion(TARJETA_BLOQUEADA);
  else if (es(orden, "CAPT")) empezarAnimacion(TARJETA_CAPTURADA);
}

bool es(const char *texto, const char *palabra) {
  return strcmp(texto, palabra) == 0;
}

void cambiarEstadoBase(EstadoBase nuevo) {
  estadoBase = nuevo;
  if (animacion == NINGUNA) mostrarEstadoBase();
}

void enviarTarjeta(const char *uid) {
  Serial.print(F("UID:"));
  Serial.println(uid);
}

void enviarTecla(char tecla) {
  Serial.print(F("KEY:"));
  Serial.println(tecla);
}

void enviarAmbiente(float temperatura, float humedad, uint8_t velocidad) {
  char textoT[8], textoH[8];
  dtostrf(temperatura, 1, 1, textoT);
  dtostrf(humedad, 1, 1, textoH);
  Serial.print(F("ENV:T="));
  Serial.print(textoT);
  Serial.print(F(";H="));
  Serial.print(textoH);
  Serial.print(F(";PWM="));
  Serial.println(velocidad);
}

void enviarError(const __FlashStringHelper *texto) {
  Serial.print(F("ERR:"));
  Serial.println(texto);
}


// ================= Nodo B: tarjeta y teclado =================
void revisarTarjeta() {
  if (!lectorRfid.PICC_IsNewCardPresent() || !lectorRfid.PICC_ReadCardSerial()) return;

  char uid[15];
  copiarUidComoTexto(uid);
  soltarTarjeta();

  if (esLaMismaTarjetaDeHaceUnRato(uid)) return;
  recordarTarjeta(uid);
  enviarTarjeta(uid);
}

// 4 bytes = 8 letras, 7 bytes = 14 letras.
void copiarUidComoTexto(char *destino) {
  uint8_t bytes = min(lectorRfid.uid.size, (byte)7);
  for (uint8_t i = 0; i < bytes; i++) {
    sprintf(destino + i * 2, "%02X", lectorRfid.uid.uidByte[i]);
  }
  destino[bytes * 2] = '\0';
}

void soltarTarjeta() {
  lectorRfid.PICC_HaltA();
  lectorRfid.PCD_StopCrypto1();
}

bool esLaMismaTarjetaDeHaceUnRato(const char *uid) {
  return es(uid, ultimaTarjeta) && millis() - horaUltimaTarjeta < IGNORAR_MISMA_TARJETA;
}

void recordarTarjeta(const char *uid) {
  strcpy(ultimaTarjeta, uid);
  horaUltimaTarjeta = millis();
}

// Reinicia el RC522 si deja de responder.
void vigilarLectorRfid() {
  if (millis() - ultimaRevisionRfid < REVISAR_RFID_CADA) return;
  ultimaRevisionRfid = millis();

  byte version = lectorRfid.PCD_ReadRegister(MFRC522::VersionReg);
  if (version == 0x00 || version == 0xFF) {
    enviarError(F("RC522 sin respuesta, reiniciando"));
    lectorRfid.PCD_Init();
  }
}

void revisarTeclado() {
  char tecla = teclado.getKey();
  if (tecla) enviarTecla(tecla);
}


// ================= Nodo A: ambiente =================
void revisarAmbiente() {
  if (millis() - ultimaMedicion < CADA_CUANTO_MEDIR) return;
  ultimaMedicion = millis();

  float temperatura, humedad;
  if (!medir(temperatura, humedad)) {
    anotarFalloDelSensor();
    return;
  }
  fallosSeguidos = 0;
  guardarMuestra(temperatura, humedad);

  float temperaturaPromedio = promedio(temperaturas);
  float humedadPromedio = constrain(promedio(humedades), 0.0, 100.0);
  uint8_t velocidad = velocidadSegunTemperatura(temperaturaPromedio);

  fijarVelocidad(velocidad);
  enviarAmbiente(temperaturaPromedio, humedadPromedio, velocidad);
}

bool medir(float &temperatura, float &humedad) {
  humedad = sensor.readHumidity();
  temperatura = sensor.readTemperature();
  return !isnan(temperatura) && !isnan(humedad);
}

// Si el sensor falla, el ventilador va al máximo por seguridad.
void anotarFalloDelSensor() {
  if (fallosSeguidos < 255) fallosSeguidos++;
  if (fallosSeguidos == FALLOS_PERMITIDOS) {
    enviarError(F("DHT22 sin respuesta, ventilador al 100%"));
    ventiladorEncendido = true;
    fijarVelocidad(VELOCIDAD_MAXIMA);
  }
}

void guardarMuestra(float temperatura, float humedad) {
  temperaturas[posicionMuestra] = temperatura + CORRECCION_TEMP;
  humedades[posicionMuestra] = humedad + CORRECCION_HUM;
  posicionMuestra = (posicionMuestra + 1) % MUESTRAS;
  if (muestrasGuardadas < MUESTRAS) muestrasGuardadas++;
}

float promedio(const float *valores) {
  float suma = 0;
  for (uint8_t i = 0; i < muestrasGuardadas; i++) suma += valores[i];
  return suma / muestrasGuardadas;
}

// Apagado bajo 23 °C, 35 % a 24 °C, sube en línea recta hasta 100 % a 32 °C.
uint8_t velocidadSegunTemperatura(float temperatura) {
  if (ventiladorEncendido && temperatura < T_APAGAR)     ventiladorEncendido = false;
  if (!ventiladorEncendido && temperatura >= T_ENCENDER) ventiladorEncendido = true;

  if (!ventiladorEncendido)      return 0;
  if (temperatura >= T_MAXIMA)   return VELOCIDAD_MAXIMA;
  if (temperatura <= T_ENCENDER) return VELOCIDAD_MINIMA;

  float avance = (temperatura - T_ENCENDER) / (T_MAXIMA - T_ENCENDER);
  return VELOCIDAD_MINIMA + avance * (VELOCIDAD_MAXIMA - VELOCIDAD_MINIMA);
}

void fijarVelocidad(uint8_t velocidad) {
  bool estabaApagado = velocidadVentilador == 0;
  velocidadVentilador = velocidad;
  if (estabaApagado && velocidad > 0) inicioEmpujon = millis();
}

// Al arrancar, 300 ms al 100 % para que el motor empiece a girar.
void moverVentilador() {
  bool dandoEmpujon = velocidadVentilador > 0 && millis() - inicioEmpujon < EMPUJON_ARRANQUE;
  analogWrite(PIN_VENTILADOR, dandoEmpujon ? VELOCIDAD_MAXIMA : velocidadVentilador);
}
