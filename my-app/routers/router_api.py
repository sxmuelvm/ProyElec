"""Rutas: API JSON de notificaciones y de la pantalla de acceso."""
from flask import Blueprint, jsonify, request, session

from controllers import clave_controller, notificacion_controller, usuario_controller
from controllers.clave_controller import Rechazo
from seguridad.decoradores import ROLES, login_requerido, rol_requerido

bp = Blueprint("api", __name__, url_prefix="/api")


def _datos():
    datos = request.get_json(silent=True)
    return datos if isinstance(datos, dict) else {}


def _id_area(datos):
    valor = datos.get("id_area")
    return valor if isinstance(valor, int) and valor > 0 else 0


def _rechazo(r):
    return jsonify(ok=False, codigo=r.codigo, error=r.mensaje, **r.extra), 200


@bp.get("/notificaciones")
@login_requerido
def notificaciones():
    if session["id_rol"] == ROLES["admin"]:
        return jsonify(notificacion_controller.para_admin())
    return jsonify(notificacion_controller.para_usuario(session["id_usuario"]))


@bp.get("/usuarios/buscar")
@rol_requerido("admin")
def buscar_usuarios():
    """Coincidencias por cédula (10 dígitos) o por nombre (desde 3 letras), máximo 10."""
    resultados, aviso = usuario_controller.buscar((request.args.get("q") or "")[:60])
    return jsonify(aviso=aviso, usuarios=[{
        "id": u["id_usuario"],
        "nombre": f'{u["nombre_usuario"]} {u["apellido_usuario"]}',
        "cedula": u["cedula"],
        "admin": u["id_rol"] == ROLES["admin"],
    } for u in resultados[:10]])


@bp.post("/acceso/tarjeta")
@rol_requerido("usuario", "admin")
def acceso_tarjeta():
    datos = _datos()
    try:
        clave_controller.verificar_tarjeta(_id_area(datos), str(datos.get("tarjeta", ""))[:40],
                                           "WEB", session["id_usuario"])
    except Rechazo as r:
        return _rechazo(r)
    return jsonify(ok=True, siguiente="clave")


@bp.post("/acceso/clave")
@rol_requerido("usuario", "admin")
def acceso_clave():
    datos = _datos()
    try:
        segundos = clave_controller.verificar_clave(
            _id_area(datos), str(datos.get("tarjeta", ""))[:40], str(datos.get("clave", ""))[:10],
            "WEB", session["id_usuario"])
    except Rechazo as r:
        return _rechazo(r)
    return jsonify(ok=True, segundos=segundos)


@bp.post("/clave/solicitar")
@rol_requerido("usuario", "admin")
def solicitar_clave():
    error = clave_controller.solicitar(session["id_usuario"])
    if error:
        return jsonify(ok=False, error=error), 429
    return jsonify(ok=True, mensaje="Solicitud enviada al administrador.")
