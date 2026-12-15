"""Modelo: consultas SQL de la tabla acceso_area (usuario / sala / fechas)."""
from conexion.conexionBD import consultar, cursor

_ESTADO = ("CASE WHEN CURDATE() < a.fecha_desde THEN 'Programado' "
           "WHEN CURDATE() > a.fecha_hasta THEN 'Vencido' ELSE 'Vigente' END AS estado")


def listar():
    return consultar(
        "SELECT a.id_acceso_area, a.id_usuario, a.id_area, u.cedula, u.nombre_usuario, "
        "u.apellido_usuario, ar.nombre_area, a.fecha_desde, a.fecha_hasta, " + _ESTADO + " "
        "FROM acceso_area a JOIN usuarios u ON u.id_usuario = a.id_usuario "
        "JOIN area ar ON ar.id_area = a.id_area "
        "ORDER BY u.apellido_usuario, u.nombre_usuario")


def de_usuario(id_usuario):
    """Áreas asignadas al usuario (puede tener una o varias)."""
    return consultar(
        "SELECT a.id_area, ar.nombre_area, a.fecha_desde, a.fecha_hasta, " + _ESTADO + " "
        "FROM acceso_area a JOIN area ar ON ar.id_area = a.id_area "
        "WHERE a.id_usuario = %s ORDER BY ar.id_area", (id_usuario,))


def permiso_vigente(id_usuario, id_area):
    return consultar(
        "SELECT 1 FROM acceso_area WHERE id_usuario = %s AND id_area = %s "
        "AND CURDATE() BETWEEN fecha_desde AND fecha_hasta", (id_usuario, id_area),
        uno=True) is not None


def asignar(id_usuario, id_area, desde, hasta):
    """Da acceso al área; si el usuario ya la tenía, solo actualiza las fechas
    (la tabla no permite la misma área dos veces para el mismo usuario)."""
    with cursor() as cur:
        cur.execute("INSERT INTO acceso_area (id_usuario, id_area, fecha_desde, fecha_hasta) "
                    "VALUES (%s, %s, %s, %s) "
                    "ON DUPLICATE KEY UPDATE fecha_desde = VALUES(fecha_desde), "
                    "fecha_hasta = VALUES(fecha_hasta)", (id_usuario, id_area, desde, hasta))


def eliminar(id_acceso):
    with cursor() as cur:
        cur.execute("DELETE FROM acceso_area WHERE id_acceso_area = %s", (id_acceso,))
        return cur.rowcount
