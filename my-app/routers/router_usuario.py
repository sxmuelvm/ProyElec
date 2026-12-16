"""Rutas: salas del usuario y pantalla de acceso con el foco."""
from flask import Blueprint, abort, render_template

from controllers import area_controller
from hardware.arduino import puente
from seguridad.decoradores import rol_requerido

bp = Blueprint("usuario", __name__)


@bp.get("/usuario/salas")
@rol_requerido("usuario", "admin")
def salas():
    return render_template("usuario/salas.html", salas=area_controller.listar())


@bp.get("/usuario/acceso/<int:id_area>")
@rol_requerido("usuario", "admin")
def acceso(id_area):
    """Cualquiera puede abrir la pantalla; el permiso se revisa al pasar la tarjeta."""
    sala = area_controller.obtener(id_area)
    if sala is None:
        abort(404)
    return render_template("usuario/acceso.html", sala=sala, con_lector=puente.habilitado)
