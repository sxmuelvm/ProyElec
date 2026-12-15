"""Seguridad: registro de eventos en archivos (los lee Fail2Ban).

  logs/app.log     eventos del sistema y de seguridad. Líneas para Fail2Ban:
                     LOGIN_FAIL ip=<IP> cedula='...'
                     LOGIN_2FA_FAIL ip=<IP> cedula='...'
                     ACCESO_FAIL ip=<IP> motivo=...
  logs/access.log  una línea por petición (solo si LOG_ACCESOS=1; con nginx se usa su propio log)

La IP se escribe siempre ANTES de cualquier dato del usuario y estos se escriben con %r,
para que nadie pueda inyectar una línea falsa que haga banear a otra IP.
"""
import logging
from logging.handlers import RotatingFileHandler

import config

FORMATO = "%(asctime)s %(levelname)s %(name)s: %(message)s"
seguridad = logging.getLogger("tecnotech.seguridad")
accesos = logging.getLogger("tecnotech.accesos")


def _archivo(nombre):
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    manejador = RotatingFileHandler(config.LOG_DIR / nombre, maxBytes=5_000_000, backupCount=5,
                                    encoding="utf-8")
    manejador.setFormatter(logging.Formatter(FORMATO))
    return manejador


def configurar(app):
    raiz = logging.getLogger()
    if getattr(raiz, "_tecnotech_configurado", False):
        return
    raiz.setLevel(logging.INFO)
    consola = logging.StreamHandler()
    consola.setFormatter(logging.Formatter(FORMATO))
    raiz.addHandler(consola)
    try:
        raiz.addHandler(_archivo("app.log"))
        if config.LOG_ACCESOS:
            accesos.propagate = False
            accesos.addHandler(_archivo("access.log"))
    except OSError as error:                      # p. ej. sin permiso de escritura en LOG_DIR
        logging.getLogger(__name__).error("No se pudo abrir el log en %s: %s", config.LOG_DIR, error)
    raiz._tecnotech_configurado = True

    if config.LOG_ACCESOS:
        from flask import request

        @app.after_request
        def registrar_peticion(respuesta):
            if request.endpoint != "static":
                accesos.info("ACCESS ip=%s metodo=%s ruta=%r estado=%s", request.remote_addr,
                             request.method, request.path[:120], respuesta.status_code)
            return respuesta


def login_fallido(ip, cedula, segundo_factor=False):
    seguridad.warning("%s ip=%s cedula=%r", "LOGIN_2FA_FAIL" if segundo_factor else "LOGIN_FAIL",
                      ip, (cedula or "")[:10])


def acceso_fallido(ip, motivo):
    seguridad.warning("ACCESO_FAIL ip=%s motivo=%s", ip, motivo)
