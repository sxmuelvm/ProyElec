"""Controlador: CRUD de salas y su foto."""
from pathlib import Path

from sqlalchemy.exc import IntegrityError

from models import area_model
from seguridad import validaciones

_CARPETA_FOTOS = Path(__file__).resolve().parent.parent / "static" / "img" / "areas"


def _ruta_foto(id_area):
    for extension in ("png", "jpg"):
        ruta = _CARPETA_FOTOS / f"{int(id_area)}.{extension}"
        if ruta.is_file():
            return ruta
    return None


def foto(id_area):
    """(ruta relativa a static/, versión para refrescar la caché) o (None, None)."""
    ruta = _ruta_foto(id_area)
    if ruta is None:
        return None, None
    return f"img/areas/{ruta.name}", int(ruta.stat().st_mtime)


def _guardar_foto(id_area, contenido, extension):
    _CARPETA_FOTOS.mkdir(parents=True, exist_ok=True)
    anterior = _ruta_foto(id_area)
    if anterior is not None:
        anterior.unlink()
    (_CARPETA_FOTOS / f"{int(id_area)}.{extension}").write_bytes(contenido)


def listar():
    salas = area_model.listar()
    for s in salas:
        s["foto"], s["foto_v"] = foto(s["id_area"])
    return salas


def obtener(id_area):
    sala = area_model.obtener(id_area)
    if sala:
        sala["foto"], sala["foto_v"] = foto(id_area)
    return sala


def guardar(formulario, archivo_foto, id_area=None):
    """Crea o actualiza la sala y su foto. Devuelve (errores, datos_limpios)."""
    datos = {
        "nombre": validaciones.limpiar(formulario.get("nombre_area"), 50),
        "descripcion": validaciones.limpiar(formulario.get("descripcion_area"), 150),
        "ubicacion": validaciones.limpiar(formulario.get("ubicacion_area"), 100),
    }
    errores = {}
    if len(datos["nombre"]) < 3:
        errores["nombre_area"] = "Escriba el nombre de la sala (mínimo 3 caracteres)."
    elif area_model.existe_nombre(datos["nombre"], id_area or 0):
        errores["nombre_area"] = "Ya existe una sala con ese nombre."
    contenido, extension, error_foto = validaciones.leer_imagen(archivo_foto)
    if error_foto:
        errores["foto"] = error_foto
    elif contenido is None and (id_area is None or _ruta_foto(id_area) is None):
        errores["foto"] = "Seleccione una foto para la sala."
    if errores:
        return errores, datos
    if id_area:
        if not area_model.obtener(id_area):
            return {"general": "La sala no existe."}, datos
        area_model.actualizar(id_area, datos["nombre"], datos["descripcion"], datos["ubicacion"])
    else:
        id_area = area_model.crear(datos["nombre"], datos["descripcion"], datos["ubicacion"])
    if contenido:
        _guardar_foto(id_area, contenido, extension)
    return {}, datos


def eliminar(id_area):
    """Devuelve None si se eliminó o el motivo por el que no."""
    if area_model.tiene_accesos(id_area):
        return "No se puede eliminar: hay usuarios con acceso a esta sala. Quite primero esos accesos."
    try:
        if area_model.eliminar(id_area) == 0:
            return "La sala no existe."
    except IntegrityError:
        return "No se puede eliminar: la sala tiene registros asociados."
    ruta = _ruta_foto(id_area)
    if ruta is not None:
        ruta.unlink()
    return None
