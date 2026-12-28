"""Controlador: permisos de acceso por sala (una o varias por usuario; el admin tiene todas)."""
from models import acceso_model, area_model, usuario_model
from seguridad import validaciones
from seguridad.decoradores import ROLES


def listar():
    return acceso_model.listar()


def tiene_permiso(usuario, id_area):
    """usuario: fila con id_usuario e id_rol."""
    if usuario["id_rol"] == ROLES["admin"]:
        return area_model.obtener(id_area) is not None
    return acceso_model.permiso_vigente(usuario["id_usuario"], id_area)


def asignar(formulario):
    """Devuelve (errores, datos)."""
    datos = {k: (formulario.get(k) or "").strip()
             for k in ("id_usuario", "id_area", "fecha_desde", "fecha_hasta")}
    errores = {}
    usuario = usuario_model.obtener(int(datos["id_usuario"])) if datos["id_usuario"].isdigit() else None
    if usuario is None:
        errores["id_usuario"] = "Seleccione un usuario."
    elif usuario["id_rol"] == ROLES["admin"]:
        errores["id_usuario"] = "Los administradores ya tienen acceso a todas las salas."
    if not (datos["id_area"].isdigit() and area_model.obtener(int(datos["id_area"]))):
        errores["id_area"] = "Seleccione una sala."
    desde = validaciones.fecha(datos["fecha_desde"])
    hasta = validaciones.fecha(datos["fecha_hasta"])
    if desde is None:
        errores["fecha_desde"] = "Indique la fecha desde."
    if hasta is None:
        errores["fecha_hasta"] = "Indique la fecha hasta."
    elif desde and hasta < desde:
        errores["fecha_hasta"] = "La fecha hasta no puede ser anterior a la fecha desde."
    if errores:
        return errores, datos
    acceso_model.asignar(usuario["id_usuario"], int(datos["id_area"]), desde, hasta)
    return {}, datos


def eliminar(id_acceso):
    return None if acceso_model.eliminar(id_acceso) else "El acceso no existe."


def salas_de(id_usuario):
    return acceso_model.de_usuario(id_usuario)


def obtener(id_acceso):
    return acceso_model.obtener(id_acceso)


def editar(id_acceso, formulario):
    """Edita solo el período del acceso. Devuelve (errores, datos)."""
    datos = {k: (formulario.get(k) or "").strip() for k in ("fecha_desde", "fecha_hasta")}
    errores = {}
    desde = validaciones.fecha(datos["fecha_desde"])
    hasta = validaciones.fecha(datos["fecha_hasta"])
    if desde is None:
        errores["fecha_desde"] = "Indique la fecha desde."
    if hasta is None:
        errores["fecha_hasta"] = "Indique la fecha hasta."
    elif desde and hasta < desde:
        errores["fecha_hasta"] = "La fecha hasta no puede ser anterior a la fecha desde."
    if errores:
        return errores, datos
    if not acceso_model.editar(id_acceso, desde, hasta):
        errores["fecha_desde"] = "El acceso no existe."
        return errores, datos
    return {}, datos
