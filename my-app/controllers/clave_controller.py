"""Controlador: validación de ingreso a sala (web y lector RFID) y claves del administrador.

Modos de autenticación (tabla configuracion, se cambia desde la aplicación):
  1FA        solo la tarjeta.
  2FA_TOTP   tarjeta + código de 4 dígitos del autenticador propio del usuario.
  2FA_ADMIN  tarjeta + clave de 4 dígitos generada por el administrador (un solo uso).

Orden de validación (igual para la pantalla web y para el lector físico):
  1. Tarjeta con formato válido (8 o 14 hex) que pertenezca a un usuario activo.
  2. Permiso vigente para la sala (fechas desde/hasta).
  3. Formato del código (4 dígitos).
  4-6. Según el modo:
       2FA_ADMIN: se compara solo con la clave más reciente; no expirada ni usada;
                  menos de 3 intentos fallidos con esa clave.
       2FA_TOTP : la tarjeta no está bloqueada por intentos; el código corresponde al
                  intervalo actual o al anterior y no se usó antes.
"""
import hmac
import logging
import secrets

import config
from controllers import acceso_controller
from models import (area_model, auditoria_model, clave_model, configuracion_model,
                    usuario_model)
from seguridad import registro, totp, validaciones

log = logging.getLogger(__name__)


class Rechazo(Exception):
    """Ingreso rechazado. codigo: TARJETA | SIN_ACCESO | FORMATO | SIN_CLAVE |
    EXPIRADA | USADA | BLOQUEADA | INCORRECTA."""

    def __init__(self, codigo, mensaje, **extra):
        super().__init__(mensaje)
        self.codigo, self.mensaje, self.extra = codigo, mensaje, extra


def modo():
    return configuracion_model.obtener()["modo_auth"]


# ---------------- Generación (modo 2FA_ADMIN) ----------------
def generar(id_usuario):
    """Crea la clave del usuario (vigente VIGENCIA_CLAVE_MIN minutos). Devuelve la fila creada o None."""
    usuario = usuario_model.obtener(id_usuario)
    if usuario is None:
        return None
    valor = "".join(secrets.choice(config.CARACTERES_CLAVE) for _ in range(config.LONGITUD_CLAVE))
    clave_model.crear(id_usuario, valor, config.VIGENCIA_CLAVE_MIN)
    auditoria_model.registrar("CLAVE_GENERADA", id_usuario=id_usuario)
    return clave_model.ultima(id_usuario)


def estado_clave(id_usuario):
    """Estado de la última clave: None | dict con estado Vigente/Expirada/Usada/Bloqueada."""
    ultima = clave_model.ultima(id_usuario)
    if ultima is None:
        return None
    fallos = auditoria_model.contar_desde_ultima_clave(id_usuario, "CLAVE_INCORRECTA")
    if ultima["estado"] == "Vigente" and fallos >= config.INTENTOS_CLAVE:
        ultima["estado"] = "Bloqueada"
    ultima["fallos"] = fallos
    return ultima


# ---------------- Validación ----------------
def _tarjeta_y_permiso(id_area, tarjeta_texto, origen, id_sesion):
    """Pasos 1 y 2. Devuelve (usuario, tarjeta)."""
    tarjeta = validaciones.tarjeta(tarjeta_texto)
    registro_tarjeta = (tarjeta_texto or "").strip().upper()[:20] or None
    if area_model.obtener(id_area) is None:
        raise Rechazo("SIN_ACCESO", "La sala no existe.")
    usuario = usuario_model.por_tarjeta(tarjeta) if tarjeta else None
    if usuario is None or (id_sesion is not None and usuario["id_usuario"] != id_sesion):
        auditoria_model.registrar("TARJETA_INVALIDA", origen, id_sesion, id_area, registro_tarjeta)
        if tarjeta is None:
            longitudes = " o ".join(str(n) for n in config.LONGITUDES_TARJETA)
            raise Rechazo("TARJETA", f"El código de tarjeta tiene {longitudes} caracteres (0-9, A-F).")
        raise Rechazo("TARJETA", "La tarjeta no corresponde a su usuario."
                      if id_sesion is not None else "Tarjeta no registrada.")
    if not acceso_controller.tiene_permiso(usuario, id_area):
        auditoria_model.registrar("SIN_ACCESO", origen, usuario["id_usuario"], id_area, tarjeta)
        raise Rechazo("SIN_ACCESO", "No tiene acceso.")
    return usuario, tarjeta


def verificar_tarjeta(id_area, tarjeta_texto, origen="WEB", id_sesion=None):
    """Primer paso de la pantalla de acceso. Lanza Rechazo si no pasa."""
    return _tarjeta_y_permiso(id_area, tarjeta_texto, origen, id_sesion)[0]


def conceder(usuario, id_area, tarjeta, origen="WEB", detalle=None):
    """Registra el acceso y, si la sala es la del lector físico, abre la cerradura (servo).
    Devuelve los segundos que la luz queda encendida en la pantalla web."""
    auditoria_model.registrar("ACCESO_CONCEDIDO", origen, usuario["id_usuario"], id_area, tarjeta,
                              detalle=detalle or modo())
    log.info("acceso concedido id_usuario=%s id_area=%s origen=%s", usuario["id_usuario"], id_area, origen)
    if origen == "WEB":
        from hardware import puente
        if configuracion_model.obtener()["id_area_lector"] == id_area:
            puente.enviar("OPEN")
    return config.SEGUNDOS_FOCO


def acceso_un_factor(id_area, tarjeta_texto, origen="WEB", id_sesion=None):
    """Modo 1FA: la tarjeta válida basta. Devuelve los segundos de apertura."""
    usuario, tarjeta = _tarjeta_y_permiso(id_area, tarjeta_texto, origen, id_sesion)
    return conceder(usuario, id_area, tarjeta, origen)


def _verificar_clave_admin(usuario, id_area, tarjeta, clave, origen):
    """Pasos 4 a 6 del modo 2FA_ADMIN (lógica original del sistema)."""
    id_usuario = usuario["id_usuario"]
    estado = estado_clave(id_usuario)                                         # paso 4
    if estado is None:
        raise Rechazo("SIN_CLAVE", "No tiene una clave generada. Pida una al administrador.")
    if estado["estado"] == "Usada":                                          # paso 5
        raise Rechazo("USADA", "Esta clave ya fue usada. Pida una nueva.")
    if estado["estado"] == "Expirada":
        auditoria_model.registrar("CLAVE_EXPIRADA", origen, id_usuario, id_area, tarjeta)
        raise Rechazo("EXPIRADA", "Clave expirada.")
    if estado["estado"] == "Bloqueada":                                      # paso 6
        raise Rechazo("BLOQUEADA", f"Agotó los {config.INTENTOS_CLAVE} intentos. Pida una nueva clave.")

    if not hmac.compare_digest(clave, estado["clave"]):
        auditoria_model.registrar("CLAVE_INCORRECTA", origen, id_usuario, id_area, tarjeta)
        restantes = config.INTENTOS_CLAVE - estado["fallos"] - 1
        if restantes <= 0:
            auditoria_model.registrar("CLAVE_BLOQUEADA", origen, id_usuario, id_area, tarjeta)
            raise Rechazo("BLOQUEADA", f"Agotó los {config.INTENTOS_CLAVE} intentos. Pida una nueva clave.")
        raise Rechazo("INCORRECTA", "Clave incorrecta.", intentos_restantes=restantes)
    if not clave_model.marcar_usada(estado["id_clave"]):                      # un solo uso, atómico
        raise Rechazo("USADA", "Esta clave ya fue usada. Pida una nueva.")


def totp_bloqueado(id_usuario):
    return auditoria_model.fallos_totp_recientes(id_usuario, config.BLOQUEO_TOTP_MIN) >= config.INTENTOS_TOTP


def _verificar_totp(usuario, id_area, tarjeta, clave, origen):
    """Pasos 4 a 6 del modo 2FA_TOTP."""
    id_usuario = usuario["id_usuario"]
    if totp_bloqueado(id_usuario):
        raise Rechazo("BLOQUEADA", f"Tarjeta bloqueada por {config.INTENTOS_TOTP} códigos incorrectos. "
                                   f"Espere {config.BLOQUEO_TOTP_MIN} minutos.")
    secreto, ultimo_paso = usuario_model.totp_de(id_usuario)
    if not secreto:
        auditoria_model.registrar("TOTP_SIN_REGISTRO", origen, id_usuario, id_area, tarjeta)
        raise Rechazo("SIN_CLAVE", "No tiene un autenticador registrado. Pida al administrador que lo active.")
    resultado, paso = totp.verificar(secreto, clave, ultimo_paso)
    if resultado == "OK" and not usuario_model.marcar_paso_totp(id_usuario, paso):
        resultado = "REUSADO"                                # otro intento lo usó en el mismo instante
    if resultado == "REUSADO":
        auditoria_model.registrar("TOTP_REUSADO", origen, id_usuario, id_area, tarjeta)
        raise Rechazo("USADA", "Ese código ya se usó. Espere el siguiente código del autenticador.")
    if resultado != "OK":
        auditoria_model.registrar("TOTP_INCORRECTO", origen, id_usuario, id_area, tarjeta)
        restantes = config.INTENTOS_TOTP - auditoria_model.fallos_totp_recientes(id_usuario, config.BLOQUEO_TOTP_MIN)
        if restantes <= 0:
            auditoria_model.registrar("TOTP_BLOQUEADO", origen, id_usuario, id_area, tarjeta)
            raise Rechazo("BLOQUEADA", f"Tarjeta bloqueada por {config.BLOQUEO_TOTP_MIN} minutos.")
        raise Rechazo("INCORRECTA", "Código incorrecto.", intentos_restantes=restantes)


def verificar_clave(id_area, tarjeta_texto, clave_texto, origen="WEB", id_sesion=None):
    """Segundo paso. Devuelve los segundos que la puerta queda abierta o lanza Rechazo."""
    usuario, tarjeta = _tarjeta_y_permiso(id_area, tarjeta_texto, origen, id_sesion)
    modo_actual = modo()
    if modo_actual == "1FA":
        return conceder(usuario, id_area, tarjeta, origen)

    clave = validaciones.clave(clave_texto)                                   # paso 3
    if clave is None:
        raise Rechazo("FORMATO", f"El código tiene {config.LONGITUD_CLAVE} dígitos.")
    try:
        if modo_actual == "2FA_TOTP":
            _verificar_totp(usuario, id_area, tarjeta, clave, origen)
        else:
            _verificar_clave_admin(usuario, id_area, tarjeta, clave, origen)
    except Rechazo as r:
        if origen == "WEB":
            from flask import request
            registro.acceso_fallido(request.remote_addr, r.codigo)
        raise
    return conceder(usuario, id_area, tarjeta, origen)


# ---------------- Solicitud de nueva clave (modo 2FA_ADMIN) ----------------
def motivo_para_no_pedir(id_usuario):
    """None si el usuario puede pedir una clave nueva; si no, el motivo para mostrarle."""
    if modo() != "2FA_ADMIN":
        return "El sistema usa el autenticador; no necesita pedir clave."
    estado = estado_clave(id_usuario)
    if estado and estado["estado"] == "Vigente":
        return "Tiene una clave vigente."
    if auditoria_model.solicitud_pendiente(id_usuario, config.ESPERA_SOLICITUD_MIN):
        return "Solicitud enviada. Espere a que el administrador genere su clave."
    return None


def solicitar(id_usuario):
    """El usuario pide una nueva clave al administrador. Devuelve None o el motivo del rechazo."""
    motivo = motivo_para_no_pedir(id_usuario)
    if motivo:
        return motivo
    auditoria_model.registrar("SOLICITUD_CLAVE", id_usuario=id_usuario)
    return None
