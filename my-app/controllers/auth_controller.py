"""Controlador: inicio y cierre de sesión con bloqueo por intentos fallidos."""
import logging
import secrets
import time

from flask import session
from werkzeug.security import check_password_hash

import config
from models import auditoria_model, usuario_model
from seguridad import validaciones

log = logging.getLogger(__name__)
_HASH_FALSO = ("scrypt:32768:8:1$AAAAAAAAAAAAAAAA$"
               "0000000000000000000000000000000000000000000000000000000000000000"
               "0000000000000000000000000000000000000000000000000000000000000000")
_ERROR_GENERICO = "Cédula o contraseña incorrecta."


def iniciar_sesion(cedula, password):
    """Devuelve None si el ingreso fue correcto, o el mensaje de error a mostrar."""
    cedula = validaciones.cedula(cedula)
    password = password or ""
    if not cedula or not password or len(password) > 64:
        return _ERROR_GENERICO

    usuario = usuario_model.para_login(cedula)
    if usuario is None:
        check_password_hash(_HASH_FALSO, password)      # mismo tiempo de respuesta
        return _ERROR_GENERICO

    if auditoria_model.fallos_login_recientes(usuario["id_usuario"],
                                              config.BLOQUEO_LOGIN_MIN) >= config.INTENTOS_LOGIN:
        log.warning("login bloqueado id_usuario=%s", usuario["id_usuario"])
        return (f"Cuenta bloqueada por {config.INTENTOS_LOGIN} intentos fallidos. "
                f"Intente de nuevo en {config.BLOQUEO_LOGIN_MIN} minutos.")

    if not check_password_hash(usuario["password"], password):
        auditoria_model.registrar("LOGIN_FALLIDO", id_usuario=usuario["id_usuario"])
        return _ERROR_GENERICO

    session.clear()                                       # evita fijación de sesión
    session.permanent = True
    session["id_usuario"] = usuario["id_usuario"]
    session["id_rol"] = usuario["id_rol"]
    session["nombre"] = f'{usuario["nombre_usuario"]} {usuario["apellido_usuario"]}'
    session["actividad"] = int(time.time())
    session["csrf"] = secrets.token_urlsafe(32)
    auditoria_model.registrar("LOGIN_OK", id_usuario=usuario["id_usuario"])
    return None


def cerrar_sesion():
    if "id_usuario" in session:
        auditoria_model.registrar("LOGOUT", id_usuario=session["id_usuario"])
    session.clear()
