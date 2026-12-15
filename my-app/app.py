"""Crea la aplicación Flask: configuración, seguridad, registro de eventos, rutas y Arduino."""
import logging

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

import config
from seguridad import cabeceras, registro

log = logging.getLogger(__name__)


def crear_app(iniciar_arduino=True):
    app = Flask(__name__)
    app.config.from_object(config.Config)
    if len(app.config["SECRET_KEY"]) < 32:
        raise RuntimeError("Falta SECRET_KEY en el .env (mínimo 32 caracteres).")
    if config.DETRAS_DE_PROXY:
        # nginx (Linux) o Cloud Run envían la IP real en X-Forwarded-For; sin esto todas las
        # peticiones parecerían venir de 127.0.0.1 y Fail2Ban no podría bloquear al atacante.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    registro.configurar(app)
    cabeceras.registrar(app)

    # Entidades ORM y auditoría automática (eventos de SQLAlchemy)
    from conexion.conexionBD import cerrar_sesion_hilo
    from models import auditoria_automatica, entidades  # noqa: F401  (registra los eventos)
    app.teardown_appcontext(cerrar_sesion_hilo)

    from routers import (router_admin, router_api, router_auth, router_errores, router_usuario)
    for modulo in (router_auth, router_admin, router_usuario, router_api, router_errores):
        app.register_blueprint(modulo.bp)

    @app.context_processor
    def datos_comunes():
        from flask import session
        from hardware import puente
        from models import configuracion_model
        modo = None
        if "id_usuario" in session:
            try:
                modo = configuracion_model.obtener()["modo_auth"]
            except Exception:                     # la página de error no debe fallar por la base
                log.exception("no se pudo leer la configuración")
        return {
            "sesion_nombre": session.get("nombre", ""),
            "sesion_id": session.get("id_usuario"),
            "es_admin": session.get("id_rol") == 1,
            "longitudes_tarjeta": config.LONGITUDES_TARJETA,
            "vigencia_clave_min": config.VIGENCIA_CLAVE_MIN,
            "modo_auth": modo,
            "modos_auth": config.MODOS_AUTH,
            "lector_habilitado": puente.habilitado,
        }

    if iniciar_arduino:
        from controllers import lector_controller
        lector_controller.iniciar()

    return app
