"""Rutas: salas del usuario y pantalla de acceso con el foco."""
from flask import Blueprint, abort, flash, redirect, render_template, session, url_for

from controllers import acceso_controller, area_controller
from models import auditoria_model
from seguridad.decoradores import rol_requerido

bp = Blueprint("usuario", __name__)


def _usuario_sesion():
    return {"id_usuario": session["id_usuario"], "id_rol": session["id_rol"]}


@bp.get("/usuario/salas")
@rol_requerido("usuario", "admin")
def salas():
    return render_template("usuario/salas.html", salas=area_controller.listar())


@bp.get("/usuario/acceso/<int:id_area>")
@rol_requerido("usuario", "admin")
def acceso(id_area):
    sala = area_controller.obtener(id_area)
    if sala is None:
        abort(404)
    if not acceso_controller.tiene_permiso(_usuario_sesion(), id_area):
        auditoria_model.registrar("SIN_ACCESO", "WEB", session["id_usuario"], id_area)
        flash(sala["nombre_area"], "sin_acceso")
        return redirect(url_for("usuario.salas"))
    return render_template("usuario/acceso.html", sala=sala)
