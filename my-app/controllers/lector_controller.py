"""Controlador del lector físico (nodo B) y del nodo ambiental (nodo A).

Recibe las líneas del Arduino, aplica la MISMA validación que la pantalla web
(clave_controller) y responde con comandos para el LED y el servo.

Modos del lector
  SCAN   (normal) una tarjeta inicia el ingreso a la sala configurada como "sala del lector".
  CREAR  el administrador pulsa "Leer tarjeta" en el formulario de usuarios: la siguiente
         tarjeta NO abre la puerta; su UID se entrega al formulario.

Fases del ingreso en SCAN
  REPOSO -> (tarjeta válida, modo 2FA) -> ESPERANDO_CODIGO -> (#) -> OPEN | DENY
  En ESPERANDO_CODIGO:  dígito = se agrega (máx. 4) | * = borra todo | # = envía.
  Si pasan VENTANA_CODIGO_SEG sin enviar, se cancela (TIEMPO_AGOTADO).

Nodo ambiental: cada lectura actualiza el panel en vivo; en la base se guarda una cada
intervalo_guardado_seg y otra inmediata cada vez que la temperatura cruza el umbral.
"""
import logging
import threading
import time
from datetime import datetime

import config
from conexion.conexionBD import cerrar_sesion_hilo
from controllers import clave_controller
from controllers.clave_controller import Rechazo
from hardware import puente
from models import auditoria_model, configuracion_model, lectura_model

log = logging.getLogger(__name__)

_MENSAJES = {
    "TARJETA": "Tarjeta no registrada",
    "SIN_ACCESO": "Sin acceso a la sala",
    "SIN_CLAVE": "Sin código disponible",
    "EXPIRADA": "Clave expirada",
    "USADA": "Código ya usado",
    "BLOQUEADA": "Tarjeta bloqueada",
    "INCORRECTA": "Código incorrecto",
    "FORMATO": "Código incompleto",
}


class Lector:
    def __init__(self):
        self._candado = threading.RLock()
        self._reiniciar()
        self.modo_lector = "SCAN"
        self.crear_hasta = 0.0
        self.captura = None                    # {"uid", "hora"} en modo CREAR
        self.ultimo = None                     # último evento para el panel
        self.ambiente = None                   # última lectura del nodo A
        self._alerta = None
        self._ultimo_guardado = 0.0
        self._config = None
        self._config_leida = 0.0

    # ------------------------------------------------------------------ utilidades
    def _reiniciar(self):
        self.fase = "REPOSO"
        self.uid = None
        self.usuario = None
        self.digitos = ""
        self.limite = 0.0

    def _cfg(self):
        """Configuración en caché 5 s (el nodo ambiental envía cada 2,5 s)."""
        if self._config is None or time.time() - self._config_leida > 5:
            self._config = configuracion_model.obtener()
            self._config_leida = time.time()
        return self._config

    def olvidar_configuracion(self):
        """La pantalla de Configuración la llama al guardar para aplicar el cambio al instante."""
        self._config = None

    def _evento(self, texto, tipo="info"):
        self.ultimo = {"texto": texto, "tipo": tipo, "hora": datetime.now().strftime("%H:%M:%S")}
        log.info("lector: %s", texto)

    def _enviar(self, *comandos):
        for comando in comandos:
            puente.enviar(comando)

    # ------------------------------------------------------------------ entrada del Arduino
    def al_recibir(self, linea):
        try:
            with self._candado:
                if linea == "READY":
                    self._reiniciar()
                    self._enviar("IDLE")
                    self._evento("Arduino listo")
                elif linea.startswith("ENV:"):
                    self._ambiente(linea[4:])
                elif linea.startswith("UID:"):
                    self._tarjeta(linea[4:].strip().upper())
                elif linea.startswith("KEY:"):
                    self._tecla(linea[4:5])
                elif linea.startswith("ERR:"):
                    self._evento("Arduino: " + linea[4:60], "error")
        finally:
            cerrar_sesion_hilo()              # cada mensaje usa su propia conexión a la base

    def al_conectar(self):
        try:
            auditoria_model.registrar("ARDUINO_CONECTADO", "SISTEMA", detalle=puente.puerto)
        finally:
            cerrar_sesion_hilo()

    def al_desconectar(self):
        with self._candado:
            self._reiniciar()
            self._evento("Arduino desconectado", "error")
        try:
            auditoria_model.registrar("ARDUINO_DESCONECTADO", "SISTEMA", detalle=puente.puerto)
        finally:
            cerrar_sesion_hilo()

    def periodico(self):
        """Se llama en cada vuelta del hilo serie (≈ 2 veces por segundo)."""
        with self._candado:
            ahora = time.time()
            if self.modo_lector == "CREAR" and ahora > self.crear_hasta:
                self.modo_lector = "SCAN"
                self._enviar("IDLE")
            if self.fase == "ESPERANDO_CODIGO" and ahora > self.limite:
                try:
                    auditoria_model.registrar("TIEMPO_AGOTADO", "RFID", self.usuario["id_usuario"],
                                              self._cfg()["id_area_lector"], self.uid)
                finally:
                    cerrar_sesion_hilo()
                self._evento(f"Tiempo agotado para {self.usuario['nombre']}", "error")
                self._reiniciar()
                self._enviar("IDLE", "DENY")

    # ------------------------------------------------------------------ nodo B: acceso
    def _tarjeta(self, uid):
        if self.modo_lector == "CREAR":
            self.captura = {"uid": uid, "hora": datetime.now().strftime("%H:%M:%S")}
            self.modo_lector = "SCAN"
            auditoria_model.registrar("TARJETA_CAPTURADA", "RFID", tarjeta=uid[:20])
            self._evento(f"Tarjeta {uid} leída para registro")
            self._enviar("IDLE", "CAPT")
            return

        self._reiniciar()
        id_area = self._cfg()["id_area_lector"]
        if id_area is None:
            self._evento("El lector no tiene sala asignada (Configuración)", "error")
            self._enviar("IDLE", "DENY")
            return
        try:
            usuario = clave_controller.verificar_tarjeta(id_area, uid, "RFID")
        except Rechazo as r:
            self._evento(f"{_MENSAJES.get(r.codigo, r.mensaje)} ({uid})", "error")
            self._enviar("IDLE", "DENY")
            return

        nombre = f'{usuario["nombre_usuario"]} {usuario["apellido_usuario"]}'
        modo = self._cfg()["modo_auth"]
        if modo == "1FA":
            clave_controller.conceder(usuario, id_area, uid, "RFID")
            self._evento(f"Acceso concedido a {nombre}", "exito")
            self._enviar("IDLE", "OPEN")
            return
        if modo == "2FA_TOTP" and clave_controller.totp_bloqueado(usuario["id_usuario"]):
            self._evento(f"Tarjeta de {nombre} bloqueada por intentos", "error")
            self._enviar("IDLE", "LOCK")
            return

        self.fase = "ESPERANDO_CODIGO"
        self.uid = uid
        self.usuario = {"id_usuario": usuario["id_usuario"], "nombre": nombre}
        self.limite = time.time() + config.VENTANA_CODIGO_SEG
        self._evento(f"{nombre}: esperando código")
        self._enviar("WAIT")

    def _tecla(self, tecla):
        if self.fase != "ESPERANDO_CODIGO":
            return
        if tecla == "*":
            self.digitos = ""
        elif tecla.isdigit():
            if len(self.digitos) < config.LONGITUD_CLAVE:
                self.digitos += tecla
        elif tecla == "#":
            self._enviar_codigo()

    def _enviar_codigo(self):
        id_area = self._cfg()["id_area_lector"]
        nombre = self.usuario["nombre"]
        try:
            clave_controller.verificar_clave(id_area, self.uid, self.digitos, "RFID")
        except Rechazo as r:
            texto = _MENSAJES.get(r.codigo, r.mensaje)
            if r.codigo in ("INCORRECTA", "FORMATO"):
                restantes = r.extra.get("intentos_restantes")
                if restantes:
                    texto += f" · quedan {restantes} intentos"
                self._evento(f"{nombre}: {texto}", "error")
                self.digitos = ""
                self.limite = time.time() + config.VENTANA_CODIGO_SEG
                self._enviar("WAIT", "DENY")          # sigue esperando otro intento
                return
            self._evento(f"{nombre}: {texto}", "error")
            self._reiniciar()
            self._enviar("IDLE", "LOCK" if r.codigo == "BLOQUEADA" else "DENY")
            return
        self._evento(f"Acceso concedido a {nombre}", "exito")
        self._reiniciar()
        self._enviar("IDLE", "OPEN")

    # ------------------------------------------------------------------ nodo A: ambiente
    def _ambiente(self, texto):
        try:
            valores = dict(par.split("=", 1) for par in texto.split(";") if "=" in par)
            temperatura = float(valores["T"])
            humedad = float(valores["H"])
            pwm = max(0, min(255, int(float(valores.get("PWM", 0)))))
        except (KeyError, ValueError):
            log.warning("lectura ambiental inválida: %r", texto[:60])
            return
        if not (-40 <= temperatura <= 80 and 0 <= humedad <= 100):
            log.warning("lectura fuera de rango: %s °C %s %%", temperatura, humedad)
            return
        cfg = self._cfg()
        alerta = temperatura >= cfg["umbral_alerta"]
        self.ambiente = {"temperatura": temperatura, "humedad": humedad, "pwm": pwm,
                         "porcentaje": round(pwm * 100 / 255), "alerta": alerta,
                         "hora": datetime.now().strftime("%H:%M:%S"), "marca": time.time()}
        ahora = time.time()
        # la primera lectura solo genera evento si ya llega en alerta
        cambio = alerta != self._alerta if self._alerta is not None else alerta
        if cambio:
            evento = "ALERTA_TEMPERATURA" if alerta else "TEMPERATURA_NORMAL"
            auditoria_model.registrar(evento, "SISTEMA", id_area=cfg["id_area_lector"],
                                      detalle=f"{temperatura:.1f} °C (umbral {cfg['umbral_alerta']:.1f} °C)")
            self._evento(f"{'Alerta' if alerta else 'Normal'}: {temperatura:.1f} °C", "error" if alerta else "exito")
        if cambio or ahora - self._ultimo_guardado >= cfg["intervalo_guardado_seg"]:
            lectura_model.guardar(cfg["id_area_lector"], temperatura, humedad, pwm, alerta)
            self._ultimo_guardado = ahora
        self._alerta = alerta

    # ------------------------------------------------------------------ desde la web
    def activar_crear(self):
        """Modo CREAR: la próxima tarjeta se entrega al formulario de usuarios."""
        with self._candado:
            self._reiniciar()
            self.modo_lector = "CREAR"
            self.crear_hasta = time.time() + config.LECTOR_CREAR_SEG
            self.captura = None
            self._evento("Acerque la tarjeta al lector para registrarla")
            self._enviar("WAIT")
            return config.LECTOR_CREAR_SEG

    def cancelar_crear(self):
        with self._candado:
            if self.modo_lector == "CREAR":
                self.modo_lector = "SCAN"
                self._enviar("IDLE")

    def tomar_captura(self):
        """Entrega (y olvida) el UID capturado en modo CREAR."""
        with self._candado:
            captura, self.captura = self.captura, None
            return captura

    def estado(self, mostrar_codigo=False):
        with self._candado:
            ambiente = dict(self.ambiente) if self.ambiente else None
            if ambiente:
                ambiente["reciente"] = time.time() - ambiente.pop("marca") < 15
            return {
                "habilitado": puente.habilitado,
                "conectado": puente.conectado,
                "puerto": puente.puerto,
                "modo_lector": self.modo_lector,
                "fase": self.fase,
                "usuario": self.usuario["nombre"] if self.usuario else None,
                "digitos": len(self.digitos),
                "codigo": self.digitos if mostrar_codigo else None,
                "segundos": max(0, int(self.limite - time.time())) if self.fase == "ESPERANDO_CODIGO" else 0,
                "crear_segundos": max(0, int(self.crear_hasta - time.time())) if self.modo_lector == "CREAR" else 0,
                "ultimo": self.ultimo,
                "ambiente": ambiente,
            }


lector = Lector()


def iniciar():
    """Arranca el hilo del Arduino si SERIAL_PUERTO está definido en el .env."""
    if config.SERIAL_PUERTO:
        puente.iniciar(config.SERIAL_PUERTO, config.SERIAL_BAUDIOS, lector.al_recibir,
                       lector.al_conectar, lector.al_desconectar, lector.periodico)
