"""Modelo: tabla area (salas)."""
from sqlalchemy import select

from conexion.conexionBD import Sesion, fila, filas, sesion
from models.entidades import AccesoArea, Area

_COLUMNAS = (Area.id_area, Area.nombre_area, Area.descripcion_area, Area.ubicacion_area)


def listar():
    return filas(Sesion().execute(select(*_COLUMNAS).order_by(Area.id_area)))


def obtener(id_area):
    return fila(Sesion().execute(select(*_COLUMNAS).where(Area.id_area == id_area)))


def existe_nombre(nombre, excluir_id=0):
    return Sesion().scalar(select(Area.id_area).where(Area.nombre_area == nombre,
                                                       Area.id_area != excluir_id)) is not None


def crear(nombre, descripcion, ubicacion):
    with sesion() as s:
        sala = Area(nombre_area=nombre, descripcion_area=descripcion, ubicacion_area=ubicacion)
        s.add(sala)
        s.flush()
        return sala.id_area


def actualizar(id_area, nombre, descripcion, ubicacion):
    with sesion() as s:
        sala = s.get(Area, id_area)
        if sala is not None:
            sala.nombre_area, sala.descripcion_area, sala.ubicacion_area = nombre, descripcion, ubicacion


def tiene_accesos(id_area):
    return Sesion().scalar(select(AccesoArea.id_acceso_area).where(AccesoArea.id_area == id_area)
                           .limit(1)) is not None


def eliminar(id_area):
    """Devuelve 1 si se eliminó, 0 si no existía."""
    with sesion() as s:
        sala = s.get(Area, id_area)
        if sala is None:
            return 0
        s.delete(sala)
        return 1
