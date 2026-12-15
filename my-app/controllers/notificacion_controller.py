"""Controlador: centro de notificaciones del administrador y del usuario."""
from controllers import clave_controller
from models import auditoria_model

_TEXTOS = {
    "CLAVE_GENERADA": "El administrador generó una clave nueva.",
    "ACCESO_CONCEDIDO": "Ingreso concedido",
    "SIN_ACCESO": "Intento de ingreso sin permiso",
    "CLAVE_INCORRECTA": "Clave incorrecta",
    "CLAVE_EXPIRADA": "Intento con clave expirada",
    "CLAVE_BLOQUEADA": "Clave bloqueada por intentos",
    "SOLICITUD_CLAVE": "Solicitó una clave nueva",
    "TOTP_INCORRECTO": "Código del autenticador incorrecto",
    "TOTP_BLOQUEADO": "Tarjeta bloqueada por intentos",
    "TIEMPO_AGOTADO": "No ingresó el código a tiempo en el lector",
}


def _hora(fecha):
    return fecha.strftime("%d/%m %H:%M")


def para_admin():
    pendientes = auditoria_model.solicitudes_pendientes()
    return {
        "rol": "admin",
        "total": len(pendientes),
        "solicitudes": [{
            "id_usuario": p["id_usuario"],
            "nombre": f'{p["nombre_usuario"]} {p["apellido_usuario"]}',
            "cedula": p["cedula"],
            "fecha": _hora(p["fecha"]),
        } for p in pendientes],
    }


def para_usuario(id_usuario):
    # La clave del administrador solo se muestra en el modo 2FA_ADMIN
    estado = clave_controller.estado_clave(id_usuario) if clave_controller.modo() == "2FA_ADMIN" else None
    clave = None
    if estado:
        clave = {
            "estado": estado["estado"],
            "vence": estado["fecha_fin"].strftime("%H:%M:%S"),
            "segundos": estado["segundos_restantes"] if estado["estado"] == "Vigente" else 0,
            "valor": estado["clave"] if estado["estado"] == "Vigente" else None,
        }
    eventos = auditoria_model.de_usuario(id_usuario)
    motivo = clave_controller.motivo_para_no_pedir(id_usuario)
    return {
        "rol": "usuario",
        "total": 1 if clave and clave["estado"] == "Vigente" else 0,
        "clave": clave,
        "solicitud_pendiente": motivo is not None and motivo.startswith("Solicitud"),
        "puede_pedir": motivo is None,
        "motivo_no_pedir": motivo or "",
        "eventos": [{
            "texto": _TEXTOS.get(e["evento"], e["evento"]) +
                     (" (lector)" if e["origen"] == "RFID" else "") +
                     (f' · {e["nombre_area"]}' if e["nombre_area"] else ""),
            "fecha": _hora(e["fecha"]),
        } for e in eventos],
    }
