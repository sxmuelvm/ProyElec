"""Controlador: inicio y cierre de sesión con bloqueo por intentos fallidos.

Los administradores con autenticador registrado inician sesión en dos pasos:
contraseña y luego el código de 4 dígitos de su autenticador (2FA).
"""
import logging
import secrets
import time

from flask import request, session

import config
from models import auditoria_model, usuario_model
from seguridad import contrasenas, registro, totp, validaciones
from seguridad.decoradores import ROLES

log = logging.getLogger(__name__)
_ERROR_GENERICO = "Cédula o contraseña incorrecta."
_VIGENCIA_PASO_2FA = 180                 # segundos para escribir el código tras la contraseña


def _bloqueado(id_usuario):
    if auditoria_model.fallos_login_recientes(id_usuario, config.BLOQUEO_LOGIN_MIN) >= config.INTENTOS_LOGIN:
        log.warning("login bloqueado id_usuario=%s", id_usuario)
        return (f"Cuenta bloqueada por {config.INTENTOS_LOGIN} intentos fallidos. "
                f"Intente de nuevo en {config.BLOQUEO_LOGIN_MIN} minutos.")
    return None


def _abrir_sesion(usuario):
    session.clear()                                       # evita fijación de sesión
    session.permanent = True
    session["id_usuario"] = usuario["id_usuario"]
    session["id_rol"] = usuario["id_rol"]
    session["nombre"] = f'{usuario["nombre_usuario"]} {usuario["apellido_usuario"]}'
    session["actividad"] = int(time.time())
    session["csrf"] = secrets.token_urlsafe(32)
    auditoria_model.registrar("LOGIN_OK", id_usuario=usuario["id_usuario"])


def iniciar_sesion(cedula, password):
    """Primer paso. Devuelve (error, requiere_2fa):
       (None, False) sesión iniciada | (None, True) falta el código 2FA | (mensaje, False) rechazo."""
    cedula = validaciones.formato_cedula(cedula)
    password = password or ""
    if not cedula or not password or len(password) > 64:
        registro.login_fallido(request.remote_addr, cedula or "")
        return _ERROR_GENERICO, False

    usuario = usuario_model.para_login(cedula)
    if usuario is None:
        contrasenas.verificar(password, contrasenas.HASH_FALSO)       # mismo tiempo de respuesta
        registro.login_fallido(request.remote_addr, cedula)
        return _ERROR_GENERICO, False

    bloqueo = _bloqueado(usuario["id_usuario"])
    if bloqueo:
        return bloqueo, False

    if not contrasenas.verificar(password, usuario["password"]):
        auditoria_model.registrar("LOGIN_FALLIDO", id_usuario=usuario["id_usuario"])
        registro.login_fallido(request.remote_addr, cedula)
        return _ERROR_GENERICO, False

    if contrasenas.requiere_migracion(usuario["password"]):          # scrypt -> bcrypt
        usuario_model.cambiar_password(usuario["id_usuario"], contrasenas.generar(password),
                                       motivo="Migración automática a bcrypt")

    if usuario["id_rol"] == ROLES["admin"] and usuario["totp_secreto"]:
        session.clear()
        session["pendiente_2fa"] = usuario["id_usuario"]
        session["pendiente_hasta"] = int(time.time()) + _VIGENCIA_PASO_2FA
        return None, True

    _abrir_sesion(usuario)
    return None, False


def hay_paso_2fa():
    return "pendiente_2fa" in session and session.get("pendiente_hasta", 0) >= time.time()


def verificar_2fa(codigo):
    """Segundo paso del administrador. Devuelve None si entró o el mensaje de error."""
    if not hay_paso_2fa():
        session.clear()
        return "El tiempo para ingresar el código terminó. Vuelva a iniciar sesión."
    id_usuario = session["pendiente_2fa"]
    usuario = usuario_model.obtener(id_usuario)
    if usuario is None:
        session.clear()
        return _ERROR_GENERICO
    bloqueo = _bloqueado(id_usuario)
    if bloqueo:
        session.clear()
        return bloqueo
    secreto, ultimo_paso = usuario_model.totp_de(id_usuario)
    valor = validaciones.clave(codigo)
    resultado, paso = totp.verificar(secreto, valor, ultimo_paso) if valor else ("INCORRECTO", None)
    if resultado != "OK" or not usuario_model.marcar_paso_totp(id_usuario, paso):
        auditoria_model.registrar("LOGIN_2FA_FALLIDO", id_usuario=id_usuario,
                                  detalle="código ya usado" if resultado == "REUSADO" else None)
        registro.login_fallido(request.remote_addr, usuario["cedula"], segundo_factor=True)
        return "Código incorrecto o ya utilizado. Espere el siguiente código si acaba de usarlo."
    _abrir_sesion(usuario)
    return None


def cerrar_sesion():
    if "id_usuario" in session:
        auditoria_model.registrar("LOGOUT", id_usuario=session["id_usuario"])
    session.clear()
