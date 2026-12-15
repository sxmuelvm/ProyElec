"""Seguridad: login_requerido y rol_requerido."""
from functools import wraps

from flask import abort, flash, jsonify, redirect, request, session, url_for

ROLES = {"admin": 1, "usuario": 2}


def _es_api():
    return request.path.startswith("/api/")


def login_requerido(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if "id_usuario" not in session:
            if _es_api():
                return jsonify(error="Su sesión terminó. Vuelva a iniciar sesión."), 401
            flash("Inicie sesión para continuar.", "error")
            return redirect(url_for("auth.login"))
        return vista(*args, **kwargs)
    return envoltura


def rol_requerido(*roles):
    """Permite la vista solo a los roles indicados. El rol sale de la sesión, nunca del cliente."""
    permitidos = {ROLES[r] for r in roles}

    def decorador(vista):
        @wraps(vista)
        @login_requerido
        def envoltura(*args, **kwargs):
            if session.get("id_rol") not in permitidos:
                abort(403)
            return vista(*args, **kwargs)
        return envoltura
    return decorador
