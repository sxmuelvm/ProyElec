"""Controlador: generación de claves y validación de ingreso a sala.

Orden de validación:
  1. Tarjeta con formato válido (8 o 14 hex) y que pertenezca al usuario.
  2. Permiso vigente para la sala (fechas desde/hasta).
  3. Formato de la clave (4 dígitos).
  4. Que exista una clave y se compare solo con la más reciente.
  5. Que no esté expirada (VIGENCIA_CLAVE_MIN) ni usada (un solo uso).
  6. Menos de 3 intentos fallidos con esa clave.
"""
import hmac
import logging
import secrets

import config
from controllers import acceso_controller
from models import area_model, auditoria_model, clave_model, usuario_model
from seguridad import validaciones

log = logging.getLogger(__name__)


class Rechazo(Exception):
    """Ingreso rechazado. codigo: TARJETA | SIN_ACCESO | FORMATO | SIN_CLAVE |
    EXPIRADA | USADA | BLOQUEADA | INCORRECTA."""

    def __init__(self, codigo, mensaje, **extra):
        super().__init__(mensaje)
        self.codigo, self.mensaje, self.extra = codigo, mensaje, extra


# ---------------- Generación ----------------
def generar(id_usuario):
    """Crea la clave del usuario (vigente 2 min). Devuelve la fila creada o None."""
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
    usada = auditoria_model.contar_desde_ultima_clave(id_usuario, "ACCESO_CONCEDIDO") > 0
    fallos = auditoria_model.contar_desde_ultima_clave(id_usuario, "CLAVE_INCORRECTA")
    if usada:
        ultima["estado"] = "Usada"
    elif fallos >= config.INTENTOS_CLAVE:
        ultima["estado"] = "Bloqueada"
    ultima["fallos"] = fallos
    return ultima


# ---------------- Validación ----------------
def _tarjeta_y_permiso(id_area, tarjeta_texto, origen, id_sesion):
    """Pasos 1 y 2. Devuelve (usuario, tarjeta)."""
    tarjeta = validaciones.tarjeta(tarjeta_texto)
    registro = (tarjeta_texto or "").strip().upper()[:20] or None
    if area_model.obtener(id_area) is None:
        raise Rechazo("SIN_ACCESO", "La sala no existe.")
    usuario = usuario_model.por_tarjeta(tarjeta) if tarjeta else None
    if usuario is None or (id_sesion is not None and usuario["id_usuario"] != id_sesion):
        auditoria_model.registrar("TARJETA_INVALIDA", origen, id_sesion, id_area, registro)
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


def verificar_clave(id_area, tarjeta_texto, clave_texto, origen="WEB", id_sesion=None):
    """Segundo paso. Devuelve los segundos que la puerta queda abierta o lanza Rechazo."""
    usuario, tarjeta = _tarjeta_y_permiso(id_area, tarjeta_texto, origen, id_sesion)
    id_usuario = usuario["id_usuario"]

    clave = validaciones.clave(clave_texto)                                   # paso 3
    if clave is None:
        raise Rechazo("FORMATO", f"La clave tiene {config.LONGITUD_CLAVE} dígitos.")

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

    auditoria_model.registrar("ACCESO_CONCEDIDO", origen, id_usuario, id_area, tarjeta)
    log.info("acceso concedido id_usuario=%s id_area=%s origen=%s", id_usuario, id_area, origen)
    return config.SEGUNDOS_FOCO


# ---------------- Solicitud de nueva clave ----------------
def motivo_para_no_pedir(id_usuario):
    """None si el usuario puede pedir una clave nueva; si no, el motivo para mostrarle."""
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
