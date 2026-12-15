"""Rutas: inicio, login (con segundo paso para administradores), logout y autenticador."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

import config
from controllers import auth_controller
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


@bp.get("/autenticador")
def autenticador():
    """Autenticador propio (como Google Authenticator). Funciona en el navegador del teléfono:
    la semilla llega en el fragmento del enlace del QR y se guarda solo en ese teléfono."""
    respuesta = render_template("autenticador.html", digitos=config.TOTP_DIGITOS,
                                intervalo=config.TOTP_INTERVALO)
    return respuesta, 200, {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


@bp.get("/salud")
def salud():
    return {"estado": "ok"}
