"""Lector físico (nodo B) y sensor de ambiente (nodo A).

Un solo lector sirve para todas las salas: el usuario pulsa "Ingresar" en la web,
el lector espera su tarjeta y, según el modo, su código en el teclado.
Modo CREAR: la tarjeta se captura para el formulario de usuarios."""
import logging
import threading
import time
from datetime import datetime

import config
from conexion.conexionBD import cerrar_sesion_hilo
from controllers import clave_controller
from controllers.clave_controller import Rechazo
from hardware.arduino import puente
from models import auditoria_model, configuracion_model, lectura_model

log = logging.getLogger(__name__)

ACTIVAS = ("TARJETA", "CODIGO")          # fases en las que el lector está ocupado


class Lector:
    def __init__(self):
        self._candado = threading.RLock()
        self.pedido = None                     # ingreso en curso (uno a la vez)
        self.modo_lector = "SCAN"
        self.crear_hasta = 0.0
        self.captura = None                    # {"uid", "hora"} en modo CREAR
        self.ultimo = None                     # último evento para el panel
        self.ambiente = None                   # última lectura del nodo A
        self._alerta = None
        self._ultimo_guardado = 0.0
        self._config = None
        self._config_leida = 0.0

    # --- utilidades ---
    def _cfg(self):
        """Configuración en caché 5 s (el nodo ambiental envía cada 2,5 s)."""
        if self._config is None or time.time() - self._config_leida > 5:
            self._config = configuracion_model.obtener()
            self._config_leida = time.time()
        return self._config

    def olvidar_configuracion(self):
        """Configuración la llama al guardar para aplicar el cambio al instante."""
        self._config = None

    def _evento(self, texto, tipo="info"):
        self.ultimo = {"texto": texto, "tipo": tipo, "hora": datetime.now().strftime("%H:%M:%S")}
        log.info("lector: %s", texto)

    def _enviar(self, *comandos):
        for comando in comandos:
            puente.enviar(comando)

    def _activo(self):
        p = self.pedido
        return p if p and p["fase"] in ACTIVAS else None

    def _terminar(self, p, fase, mensaje, comando, segundos=0, codigo=None):
        """Cierra el pedido, avisa a la web y al LED."""
        p.update(fase=fase, mensaje=mensaje, codigo=codigo, segundos=segundos,
                 tipo="exito" if fase == "CONCEDIDO" else "error")
        self._evento(f"{p['nombre']} · {p['sala']}: {mensaje}", p["tipo"])
        self._enviar("IDLE", comando)

    # --- entrada del Arduino ---
    def al_recibir(self, linea):
        try:
            with self._candado:
                if linea == "READY":
                    p = self._activo()
                    if p:
                        self._terminar(p, "RECHAZADO", "El lector se reinició. Intente de nuevo.", "DENY")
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
            p = self._activo()
            if p:
                p.update(fase="RECHAZADO", mensaje="Se desconectó el lector. Intente de nuevo.", tipo="error")
            self.modo_lector = "SCAN"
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
            p = self._activo()
            if p and ahora > p["limite"]:
                try:
                    auditoria_model.registrar("TIEMPO_AGOTADO", "RFID", p["id_usuario"], p["id_area"], p["uid"])
                finally:
                    cerrar_sesion_hilo()
                self._terminar(p, "EXPIRADO", "Se acabó el tiempo. Intente de nuevo.", "DENY")

    # --- nodo B: tarjeta y teclado ---
    def _tarjeta(self, uid):
        if self.modo_lector == "CREAR":
            self.captura = {"uid": uid, "hora": datetime.now().strftime("%H:%M:%S")}
            self.modo_lector = "SCAN"
            auditoria_model.registrar("TARJETA_CAPTURADA", "RFID", tarjeta=uid[:20])
            self._evento(f"Tarjeta {uid} leída para registro")
            self._enviar("IDLE", "CAPT")
            return

        p = self._activo()
        if p is None or p["fase"] != "TARJETA":
            # Nadie pulsó "Ingresar": el lector nunca abre solo.
            self._evento(f"Tarjeta {uid} sin solicitud de ingreso", "error")
            self._enviar("DENY")
            return

        try:
            usuario = clave_controller.verificar_tarjeta(p["id_area"], uid, "RFID", p["id_usuario"])
        except Rechazo as r:
            mensaje = (f"No tiene permiso para ingresar a la {p['sala']}." if r.codigo == "SIN_ACCESO"
                       else "Esa tarjeta no corresponde a su usuario.")
            self._terminar(p, "RECHAZADO", mensaje, "DENY", codigo=r.codigo)
            return

        modo = self._cfg()["modo_auth"]
        if modo == "1FA":
            segundos = clave_controller.conceder(usuario, p["id_area"], uid, "RFID")
            self._terminar(p, "CONCEDIDO", "Acceso concedido.", "OPEN", segundos)
            return
        if modo == "2FA_TOTP" and clave_controller.totp_bloqueado(usuario["id_usuario"]):
            self._terminar(p, "RECHAZADO", f"Tarjeta bloqueada por intentos. Espere {config.BLOQUEO_TOTP_MIN} minutos.",
                           "LOCK", codigo="BLOQUEADA")
            return

        que = "el código de su autenticador" if modo == "2FA_TOTP" else "la clave del administrador"
        p.update(fase="CODIGO", uid=uid, digitos="", limite=time.time() + config.VENTANA_CODIGO_SEG,
                 mensaje=f"Tarjeta correcta. Escriba {que} en el teclado y pulse #.", tipo="exito")
        self._evento(f"{p['nombre']} · {p['sala']}: esperando código")

    def _tecla(self, tecla):
        p = self._activo()
        if p is None or p["fase"] != "CODIGO":
            return
        if tecla == "*":
            p["digitos"] = ""
        elif tecla.isdigit():
            if len(p["digitos"]) < config.LONGITUD_CLAVE:
                p["digitos"] += tecla
        elif tecla == "#":
            self._enviar_codigo(p)

    def _enviar_codigo(self, p):
        try:
            segundos = clave_controller.verificar_clave(p["id_area"], p["uid"], p["digitos"], "RFID", p["id_usuario"])
        except Rechazo as r:
            if r.codigo in ("INCORRECTA", "FORMATO"):
                restantes = r.extra.get("intentos_restantes")
                p.update(digitos="", limite=time.time() + config.VENTANA_CODIGO_SEG, tipo="error",
                         mensaje=r.mensaje + (f" Le quedan {restantes} intentos." if restantes else " Escríbalo de nuevo."))
                self._evento(f"{p['nombre']} · {p['sala']}: {r.mensaje}", "error")
                self._enviar("DENY")                  # sigue esperando otro intento
                return
            self._terminar(p, "RECHAZADO", r.mensaje, "LOCK" if r.codigo == "BLOQUEADA" else "DENY", codigo=r.codigo)
            return
        self._terminar(p, "CONCEDIDO", "Acceso concedido.", "OPEN", segundos)

    # --- desde la web: pedidos de ingreso ---
    def iniciar_pedido(self, id_usuario, nombre, id_area, sala):
        """Pone el lector a esperar la tarjeta de este usuario. Devuelve None o el motivo del error."""
        with self._candado:
            if not puente.conectado:
                return "El lector no está conectado. Avise al administrador."
            if self.modo_lector == "CREAR":
                return "El lector está registrando una tarjeta. Espere unos segundos."
            p = self._activo()
            if p and p["id_usuario"] != id_usuario:
                return "El lector está ocupado por otro usuario. Espere unos segundos."
            self.pedido = {"id_usuario": id_usuario, "nombre": nombre, "id_area": id_area, "sala": sala,
                           "fase": "TARJETA", "uid": None, "digitos": "", "codigo": None, "segundos": 0,
                           "limite": time.time() + config.VENTANA_CODIGO_SEG,
                           "mensaje": "Esperando su tarjeta o llavero…", "tipo": "info"}
            self._evento(f"{nombre} · {sala}: esperando tarjeta")
            self._enviar("WAIT")
            return None

    def estado_pedido(self, id_usuario):
        """Lo que la pantalla de acceso necesita mostrar a este usuario."""
        with self._candado:
            p = self.pedido
            if p is None or p["id_usuario"] != id_usuario:
                return {"fase": "NINGUNO"}
            return {"fase": p["fase"], "mensaje": p["mensaje"], "tipo": p["tipo"], "codigo": p["codigo"],
                    "digitos": len(p["digitos"]), "segundos": p["segundos"],
                    "restante": max(0, int(p["limite"] - time.time())) if p["fase"] in ACTIVAS else 0}

    def cancelar_pedido(self, id_usuario):
        with self._candado:
            p = self._activo()
            if p and p["id_usuario"] == id_usuario:
                p.update(fase="CANCELADO", mensaje="Ingreso cancelado.", tipo="info")
                self._evento(f"{p['nombre']} · {p['sala']}: canceló el ingreso")
                self._enviar("IDLE")

    # --- desde la web: modo CREAR ---
    def activar_crear(self):
        """La próxima tarjeta se entrega al formulario de usuarios. Devuelve los segundos o None si está ocupado."""
        with self._candado:
            if self._activo():
                return None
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

    # --- panel de monitoreo ---
    def estado(self, mostrar_codigo=False):
        with self._candado:
            ambiente = dict(self.ambiente) if self.ambiente else None
            if ambiente:
                ambiente["reciente"] = time.time() - ambiente.pop("marca") < 15
            p = self._activo()
            fase = {"TARJETA": "ESPERANDO_TARJETA", "CODIGO": "ESPERANDO_CODIGO"}.get(p["fase"]) if p else "REPOSO"
            return {
                "habilitado": puente.habilitado,
                "conectado": puente.conectado,
                "puerto": puente.puerto,
                "modo_lector": self.modo_lector,
                "fase": fase,
                "usuario": p["nombre"] if p else None,
                "sala": p["sala"] if p else None,
                "digitos": len(p["digitos"]) if p else 0,
                "codigo": p["digitos"] if p and mostrar_codigo else None,
                "segundos": max(0, int(p["limite"] - time.time())) if p else 0,
                "crear_segundos": max(0, int(self.crear_hasta - time.time())) if self.modo_lector == "CREAR" else 0,
                "ultimo": self.ultimo,
                "ambiente": ambiente,
            }

    # --- nodo A: ambiente ---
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
            auditoria_model.registrar(evento, "SISTEMA",
                                      detalle=f"{temperatura:.1f} °C (umbral {cfg['umbral_alerta']:.1f} °C)")
            self._evento(f"{'Alerta' if alerta else 'Normal'}: {temperatura:.1f} °C", "error" if alerta else "exito")
        if cambio or ahora - self._ultimo_guardado >= cfg["intervalo_guardado_seg"]:
            lectura_model.guardar(temperatura, humedad, pwm, alerta)
            self._ultimo_guardado = ahora
        self._alerta = alerta


lector = Lector()


def iniciar():
    """Arranca el hilo del Arduino si SERIAL_PUERTO está definido en el .env."""
    if config.SERIAL_PUERTO:
        puente.iniciar(config.SERIAL_PUERTO, config.SERIAL_BAUDIOS, lector.al_recibir,
                       lector.al_conectar, lector.al_desconectar, lector.periodico)
