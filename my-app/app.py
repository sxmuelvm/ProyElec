"""Crea la aplicación Flask: configuración, seguridad, registro de eventos y rutas."""
import logging

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

import config
from seguridad import cabeceras


def crear_app():
    app = Flask(__name__)
    app.config.from_object(config.Config)
    if len(app.config["SECRET_KEY"]) < 32:
        raise RuntimeError("Falta SECRET_KEY en el .env (mínimo 32 caracteres).")
    if app.config["ENTORNO"] == "nube":
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)   # Cloud Run usa HTTPS delante

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    cabeceras.registrar(app)

    from routers import router_admin, router_api, router_auth, router_errores, router_usuario
    for modulo in (router_auth, router_admin, router_usuario, router_api, router_errores):
        app.register_blueprint(modulo.bp)

    @app.context_processor
    def datos_comunes():
        from flask import session
        return {
            "sesion_nombre": session.get("nombre", ""),
            "sesion_id": session.get("id_usuario"),
            "es_admin": session.get("id_rol") == 1,
            "longitudes_tarjeta": config.LONGITUDES_TARJETA,
            "vigencia_clave_min": config.VIGENCIA_CLAVE_MIN,
        }

    return app
