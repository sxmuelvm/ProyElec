"""Controlador: configuración del sistema (modo de autenticación y monitoreo ambiental)."""
import config
from models import configuracion_model


def obtener():
    return configuracion_model.obtener()


def guardar(formulario):
    """Devuelve (errores, datos)."""
    datos = {k: (formulario.get(k) or "").strip()
             for k in ("modo_auth", "umbral_alerta", "intervalo_guardado_seg")}
    errores = {}
    if datos["modo_auth"] not in config.MODOS_AUTH:
        errores["modo_auth"] = "Seleccione un modo de autenticación."
    try:
        umbral = round(float(datos["umbral_alerta"].replace(",", ".")), 1)
        if not 15 <= umbral <= 60:
            raise ValueError
    except ValueError:
        errores["umbral_alerta"] = "Escriba una temperatura entre 15 y 60 °C."
        umbral = None
    if datos["intervalo_guardado_seg"].isdigit() and 10 <= int(datos["intervalo_guardado_seg"]) <= 3600:
        intervalo = int(datos["intervalo_guardado_seg"])
    else:
        errores["intervalo_guardado_seg"] = "Escriba un intervalo entre 10 y 3600 segundos."
        intervalo = None
    if errores:
        return errores, datos
    configuracion_model.actualizar(datos["modo_auth"], umbral, intervalo)
    from controllers.lector_controller import lector   # import diferido: evita ciclo de imports
    lector.olvidar_configuracion()
    return {}, datos
