"""Modelo: consultas SQL de la tabla area."""
from conexion.conexionBD import consultar, ejecutar


def listar():
    return consultar("SELECT id_area, nombre_area, descripcion_area, ubicacion_area "
                     "FROM area ORDER BY id_area")


def obtener(id_area):
    return consultar("SELECT id_area, nombre_area, descripcion_area, ubicacion_area "
                     "FROM area WHERE id_area = %s", (id_area,), uno=True)


def existe_nombre(nombre, excluir_id=0):
    return consultar("SELECT 1 FROM area WHERE nombre_area = %s AND id_area <> %s",
                     (nombre, excluir_id), uno=True) is not None


def crear(nombre, descripcion, ubicacion):
    return ejecutar("INSERT INTO area (nombre_area, descripcion_area, ubicacion_area) "
                    "VALUES (%s, %s, %s)", (nombre, descripcion, ubicacion))[1]


def actualizar(id_area, nombre, descripcion, ubicacion):
    ejecutar("UPDATE area SET nombre_area = %s, descripcion_area = %s, ubicacion_area = %s "
             "WHERE id_area = %s", (nombre, descripcion, ubicacion, id_area))


def tiene_accesos(id_area):
    return consultar("SELECT 1 FROM acceso_area WHERE id_area = %s LIMIT 1",
                     (id_area,), uno=True) is not None


def eliminar(id_area):
    return ejecutar("DELETE FROM area WHERE id_area = %s", (id_area,))[0]
