"""Rutas: páginas de error genéricas (HTML) y respuestas JSON para la API."""
import logging

from flask import Blueprint, jsonify, render_template, request

bp = Blueprint("errores", __name__)
log = logging.getLogger(__name__)

_MENSAJES = {
    400: "La solicitud no es válida.",
    403: "La página que busca no existe.",        # 403 se muestra como 404: no revela que existe
    404: "La página que busca no existe.",
    405: "La página que busca no existe.",
    413: "El archivo es demasiado grande (máximo 2 MB).",
    429: "Demasiados intentos. Espere un momento.",
}


def _responder(codigo, mensaje):
    if request.path.startswith("/api/"):
        return jsonify(ok=False, error=mensaje), codigo
    plantilla = "errores/500.html" if codigo >= 500 else "errores/404.html"
    visible = 404 if codigo in (403, 405) else codigo
    return render_template(plantilla, codigo=visible, mensaje=mensaje), codigo


@bp.app_errorhandler(400)
@bp.app_errorhandler(403)
@bp.app_errorhandler(404)
@bp.app_errorhandler(405)
@bp.app_errorhandler(413)
@bp.app_errorhandler(429)
def error_cliente(error):
    mensaje = _MENSAJES.get(error.code, "La solicitud no es válida.")
    if error.code == 400 and getattr(error, "description", "").startswith("La página caducó"):
        mensaje = error.description
    return _responder(error.code, mensaje)


@bp.app_errorhandler(500)
@bp.app_errorhandler(Exception)
def error_servidor(error):
    if hasattr(error, "code") and isinstance(error.code, int) and error.code < 500:
        return _responder(error.code, _MENSAJES.get(error.code, "La solicitud no es válida."))
    log.exception("error no controlado en %s", request.path)
    return _responder(500, "Ocurrió un error interno. Intente de nuevo en unos minutos.")
