"""Rutas: API JSON de notificaciones, de la pantalla de acceso y del lector físico."""
from flask import Blueprint, jsonify, request, session

from controllers import (area_controller, clave_controller, lector_controller,
                         notificacion_controller, usuario_controller)
from controllers.clave_controller import Rechazo
from models import lectura_model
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


# --- Ingreso con el lector físico ---
@bp.post("/acceso/iniciar")
@rol_requerido("usuario", "admin")
def acceso_iniciar():
    """El usuario pulsó "Ingresar": el lector espera su tarjeta."""
    sala = area_controller.obtener(_id_area(_datos()))
    if sala is None:
        return jsonify(ok=False, error="La sala no existe."), 404
    error = lector_controller.lector.iniciar_pedido(session["id_usuario"], session["nombre"],
                                                    sala["id_area"], sala["nombre_area"])
    if error:
        return jsonify(ok=False, error=error), 409
    return jsonify(ok=True)


@bp.get("/acceso/estado")
@rol_requerido("usuario", "admin")
def acceso_estado():
    return jsonify(lector_controller.lector.estado_pedido(session["id_usuario"]))


@bp.post("/acceso/cancelar")
@rol_requerido("usuario", "admin")
def acceso_cancelar():
    lector_controller.lector.cancelar_pedido(session["id_usuario"])
    return jsonify(ok=True)


# --- Ingreso escrito a mano (solo cuando no hay Arduino configurado) ---
def _sin_lector():
    """Con lector configurado, la tarjeta debe pasarse físicamente."""
    if lector_controller.puente.habilitado:
        return jsonify(ok=False, codigo="LECTOR", error="Use el lector de tarjetas."), 409
    return None


@bp.post("/acceso/tarjeta")
@rol_requerido("usuario", "admin")
def acceso_tarjeta():
    """Paso 1. En modo 1FA la tarjeta basta y la sala se abre aquí mismo."""
    bloqueo = _sin_lector()
    if bloqueo:
        return bloqueo
    datos = _datos()
    tarjeta = str(datos.get("tarjeta", ""))[:40]
    try:
        if clave_controller.modo() == "1FA":
            segundos = clave_controller.acceso_un_factor(_id_area(datos), tarjeta, "WEB", session["id_usuario"])
            return jsonify(ok=True, segundos=segundos)
        clave_controller.verificar_tarjeta(_id_area(datos), tarjeta, "WEB", session["id_usuario"])
    except Rechazo as r:
        return _rechazo(r)
    return jsonify(ok=True, siguiente="clave")


@bp.post("/acceso/clave")
@rol_requerido("usuario", "admin")
def acceso_clave():
    bloqueo = _sin_lector()
    if bloqueo:
        return bloqueo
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


# ---------------- Lector físico y monitoreo (administrador) ----------------
@bp.get("/panel")
@rol_requerido("admin")
def panel():
    """Estado en vivo del lector y del nodo ambiental, y las últimas lecturas guardadas."""
    mostrar = request.args.get("mostrar") == "1"
    estado = lector_controller.lector.estado(mostrar_codigo=mostrar)
    lecturas = lectura_model.recientes(60)
    estado["historial"] = [{"t": l["temperatura"], "h": l["humedad"], "pwm": l["pwm"],
                            "alerta": bool(l["es_alerta"]), "hora": l["fecha"].strftime("%H:%M")}
                           for l in lecturas]
    return jsonify(estado)


@bp.post("/lector/crear")
@rol_requerido("admin")
def lector_crear():
    """Modo CREAR: la próxima tarjeta que pase por el lector se entrega al formulario."""
    if not lector_controller.puente.conectado:
        return jsonify(ok=False, error="El lector no está conectado."), 409
    segundos = lector_controller.lector.activar_crear()
    if segundos is None:
        return jsonify(ok=False, error="El lector está ocupado con un ingreso. Espere unos segundos."), 409
    return jsonify(ok=True, segundos=segundos)


@bp.get("/lector/captura")
@rol_requerido("admin")
def lector_captura():
    captura = lector_controller.lector.tomar_captura()
    estado = lector_controller.lector.estado()
    return jsonify(ok=True, uid=captura["uid"] if captura else None,
                   esperando=estado["modo_lector"] == "CREAR", segundos=estado["crear_segundos"])


@bp.post("/lector/cancelar")
@rol_requerido("admin")
def lector_cancelar():
    lector_controller.lector.cancelar_crear()
    return jsonify(ok=True)
