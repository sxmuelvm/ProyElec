"""Comunicación serie con el Arduino UNO (USB, 115200 baudios, una línea por mensaje).

Arduino -> aplicación                    Aplicación -> Arduino
  READY                  arrancó           IDLE   reposo: LED rojo fijo
  ENV:T=27.4;H=61.2;PWM=180  cada 2,5 s    WAIT   esperando código: LED azul fijo
  UID:A1B2C3D4           tarjeta leída     OPEN   LED verde + servo abierto 3 s
  KEY:5 | KEY:* | KEY:#  tecla pulsada     DENY   LED rojo intermitente 1 s
  ERR:<texto>            error del nodo    LOCK   LED rojo intermitente rápido 3 s
                                           CAPT   LED azul parpadea 2 veces (tarjeta capturada)
IDLE y WAIT fijan el estado base; OPEN, DENY, LOCK y CAPT son animaciones que, al terminar,
vuelven al estado base.

SERIAL_PUERTO (en el .env) admite:
  COM3                    Windows
  /dev/ttyUSB0            Linux (clon CH340)  |  /dev/ttyACM0 (Arduino original)
  socket://IP:PUERTO      Arduino compartido por red (plan B) o el simulador de herramientas/
"""
import logging
import threading
import time

log = logging.getLogger(__name__)


class PuenteArduino:
    """Hilo que mantiene abierto el puerto, entrega cada línea recibida y reconecta solo."""

    REINTENTO_SEG = 5

    def __init__(self):
        self._serial = None
        self._candado_escritura = threading.Lock()
        self._hilo = None
        self._detener = threading.Event()
        self.puerto = ""
        self.conectado = False
        self.ultima_linea = 0.0
        self._al_recibir = None
        self._al_conectar = None
        self._al_desconectar = None
        self._periodico = None

    # ------------------------------------------------------------------ ciclo de vida
    def iniciar(self, puerto, baudios, al_recibir, al_conectar=None, al_desconectar=None, periodico=None):
        if not puerto or self._hilo is not None:
            return
        self.puerto, self.baudios = puerto, baudios
        self._al_recibir, self._al_conectar = al_recibir, al_conectar
        self._al_desconectar, self._periodico = al_desconectar, periodico
        self._hilo = threading.Thread(target=self._bucle, name="arduino-serial", daemon=True)
        self._hilo.start()
        log.info("hilo del Arduino iniciado en %s", puerto)

    def detener(self):
        self._detener.set()
        self._cerrar()

    @property
    def habilitado(self):
        return self._hilo is not None

    # ------------------------------------------------------------------ envío
    def enviar(self, comando):
        """Envía un comando (IDLE, WAIT, OPEN, DENY, LOCK, CAPT). Devuelve True si se escribió."""
        if not self.conectado or self._serial is None:
            return False
        try:
            with self._candado_escritura:
                self._serial.write((comando + "\n").encode("ascii"))
                self._serial.flush()
            log.debug("-> %s", comando)
            return True
        except Exception as error:                     # puerto desconectado en ese instante
            log.warning("no se pudo enviar %s: %s", comando, error)
            self._marcar_desconectado()
            return False

    # ------------------------------------------------------------------ interno
    def _abrir(self):
        import serial                                   # pyserial
        conexion = serial.serial_for_url(self.puerto, baudrate=self.baudios, timeout=0.5)
        # Al abrir el puerto el Arduino se reinicia (señal DTR); se descarta lo pendiente.
        try:
            conexion.reset_input_buffer()
        except Exception:
            pass
        return conexion

    def _cerrar(self):
        if self._serial is not None:
            try:
                self._serial.close()
            except Exception:
                pass
        self._serial = None

    def _marcar_desconectado(self):
        estaba = self.conectado
        self.conectado = False
        self._cerrar()
        if estaba:
            log.warning("Arduino desconectado de %s", self.puerto)
            self._llamar(self._al_desconectar)

    def _llamar(self, funcion, *argumentos):
        if funcion is None:
            return
        try:
            funcion(*argumentos)
        except Exception:
            log.exception("error al procesar un evento del Arduino")

    def _bucle(self):
        while not self._detener.is_set():
            if not self.conectado:
                try:
                    self._serial = self._abrir()
                    self.conectado = True
                    log.info("Arduino conectado en %s", self.puerto)
                    self._llamar(self._al_conectar)
                except Exception as error:
                    log.debug("sin Arduino en %s (%s); reintento en %s s", self.puerto, error, self.REINTENTO_SEG)
                    self._llamar(self._periodico)
                    self._detener.wait(self.REINTENTO_SEG)
                    continue
            try:
                crudo = self._serial.readline()
            except Exception:
                self._marcar_desconectado()
                continue
            if crudo:
                linea = crudo.decode("ascii", errors="ignore").strip()
                if linea:
                    self.ultima_linea = time.time()
                    log.debug("<- %s", linea)
                    self._llamar(self._al_recibir, linea)
            self._llamar(self._periodico)
