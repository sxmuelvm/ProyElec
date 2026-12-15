"""Seguridad: token CSRF, cabeceras HTTP y expiración por inactividad."""
import hmac
import secrets
import time

from flask import abort, flash, jsonify, redirect, request, session, url_for

import config

_METODOS_CON_CAMBIOS = {"POST", "PUT", "PATCH", "DELETE"}
_SIN_RENOVAR = {"api.notificaciones", "api.panel", "api.lector_captura", "static"}  # sondeos: no cuentan como actividad

CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
       "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; "
       "form-action 'self'; frame-ancestors 'none'")


def token_csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def registrar(app):
    """Conecta los controles de seguridad a cada petición."""

    @app.before_request
    def controlar_inactividad():
        if "id_usuario" not in session:
            return None
        ahora = int(time.time())
        if ahora - session.get("actividad", ahora) > config.SESION_MIN * 60:
            session.clear()
            if request.path.startswith("/api/"):
                return jsonify(error="Su sesión expiró por inactividad."), 401
            flash("Su sesión expiró por inactividad. Vuelva a ingresar.", "error")
            return redirect(url_for("auth.login"))
        if request.endpoint not in _SIN_RENOVAR:
            session["actividad"] = ahora
        return None

    @app.before_request
    def verificar_csrf():
        if request.method not in _METODOS_CON_CAMBIOS:
            return None
        enviado = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
        esperado = session.get("csrf", "")
        if not esperado or not hmac.compare_digest(enviado, esperado):
            abort(400, description="La página caducó. Recárguela e intente de nuevo.")
        return None

    @app.after_request
    def cabeceras(respuesta):
        respuesta.headers["Content-Security-Policy"] = CSP
        respuesta.headers["X-Frame-Options"] = "DENY"
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["Referrer-Policy"] = "same-origin"
        respuesta.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.is_secure:
            respuesta.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if "id_usuario" in session and request.endpoint != "static":
            respuesta.headers["Cache-Control"] = "no-store"
        respuesta.headers.pop("Server", None)
        return respuesta

    app.jinja_env.globals["csrf_token"] = token_csrf
