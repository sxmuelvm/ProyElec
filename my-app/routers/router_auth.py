"""Rutas: inicio, login (con segundo paso para administradores), logout y autenticador."""
from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

import config
from controllers import auth_controller, autenticador_controller
from seguridad.decoradores import ROLES

bp = Blueprint("auth", __name__)


def _inicio_por_rol():
    if session.get("id_rol") == ROLES["admin"]:
        return redirect(url_for("admin.salas"))
    return redirect(url_for("usuario.salas"))


@bp.get("/")
def inicio():
    if "id_usuario" not in session:
        return redirect(url_for("auth.login"))
    return _inicio_por_rol()


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if "id_usuario" in session:
            return _inicio_por_rol()
        return render_template("login.html", cedula="")
    cedula = (request.form.get("cedula") or "").strip()[:10]
    error, requiere_2fa = auth_controller.iniciar_sesion(cedula, request.form.get("password"))
    if error:
        return render_template("login.html", cedula=cedula, error=error), 401
    if requiere_2fa:
        return redirect(url_for("auth.verificacion"))
    return _inicio_por_rol()


@bp.route("/login/verificacion", methods=["GET", "POST"])
def verificacion():
    """Segundo factor del administrador: código de su autenticador."""
    if "id_usuario" in session:
        return _inicio_por_rol()
    if not auth_controller.hay_paso_2fa():
        session.clear()
        flash("Inicie sesión para continuar.", "error")
        return redirect(url_for("auth.login"))
    if request.method == "GET":
        return render_template("login_2fa.html", digitos=config.TOTP_DIGITOS)
    error = auth_controller.verificar_2fa((request.form.get("codigo") or "")[:10])
    if error:
        if not auth_controller.hay_paso_2fa():
            flash(error, "error")
            return redirect(url_for("auth.login"))
        return render_template("login_2fa.html", digitos=config.TOTP_DIGITOS, error=error), 401
    return _inicio_por_rol()


@bp.post("/logout")
def logout():
    auth_controller.cerrar_sesion()
    flash("Sesión cerrada.", "exito")
    return redirect(url_for("auth.login"))


_SIN_CACHE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


@bp.get("/autenticador")
def autenticador():
    """Autenticador propio (como Google Authenticator). Funciona en el navegador del teléfono:
    la llave se guarda solo en ese teléfono y el código se calcula ahí."""
    respuesta = render_template("autenticador.html", digitos=config.TOTP_DIGITOS,
                                intervalo=config.TOTP_INTERVALO)
    return respuesta, 200, _SIN_CACHE


@bp.post("/autenticador/activar")
def autenticador_activar():
    """Entrega la llave al teléfono solo si la cédula y la contraseña son del dueño del QR."""
    datos = request.get_json(silent=True) or {}
    error, cuenta = autenticador_controller.activar(str(datos.get("ticket", ""))[:100],
                                                    str(datos.get("cedula", ""))[:10],
                                                    str(datos.get("password", ""))[:72], request.remote_addr)
    if error:
        return jsonify(ok=False, error=error), 400, _SIN_CACHE
    return jsonify(ok=True, **cuenta), 200, _SIN_CACHE


@bp.post("/autenticador/confirmar")
def autenticador_confirmar():
    """El usuario prueba el primer código: recién ahí se activa su autenticador."""
    datos = request.get_json(silent=True) or {}
    error = autenticador_controller.confirmar(str(datos.get("ticket", ""))[:100],
                                              str(datos.get("codigo", ""))[:10], request.remote_addr)
    if error:
        return jsonify(ok=False, error=error), 400, _SIN_CACHE
    return jsonify(ok=True), 200, _SIN_CACHE


@bp.get("/salud")
def salud():
    return {"estado": "ok"}
