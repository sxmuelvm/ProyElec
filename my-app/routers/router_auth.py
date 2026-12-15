"""Rutas: inicio, login y logout."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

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
    error = auth_controller.iniciar_sesion(cedula, request.form.get("password"))
    if error:
        return render_template("login.html", cedula=cedula, error=error), 401
    return _inicio_por_rol()


@bp.post("/logout")
def logout():
    auth_controller.cerrar_sesion()
    flash("Sesión cerrada.", "exito")
    return redirect(url_for("auth.login"))


@bp.get("/salud")
def salud():
    return {"estado": "ok"}
