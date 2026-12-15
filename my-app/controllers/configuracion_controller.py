"""Controlador: configuración del sistema (modo de autenticación, sala del lector, umbral)."""
import config
from models import area_model, configuracion_model


def obtener():
    return configuracion_model.obtener()


def guardar(formulario):
    """Devuelve (errores, datos)."""
    datos = {k: (formulario.get(k) or "").strip()
             for k in ("modo_auth", "id_area_lector", "umbral_alerta", "intervalo_guardado_seg")}
    errores = {}
    if datos["modo_auth"] not in config.MODOS_AUTH:
        errores["modo_auth"] = "Seleccione un modo de autenticación."
    id_area = None
    if datos["id_area_lector"]:
        if datos["id_area_lector"].isdigit() and area_model.obtener(int(datos["id_area_lector"])):
            id_area = int(datos["id_area_lector"])
        else:
            errores["id_area_lector"] = "Seleccione una sala."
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
    configuracion_model.actualizar(datos["modo_auth"], id_area, umbral, intervalo)
    from controllers.lector_controller import lector   # import diferido: evita ciclo de imports
    lector.olvidar_configuracion()
    return {}, datos
