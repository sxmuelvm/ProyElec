"""Modelo: consultas SQL de la tabla claves (estado Vigente / Expirada calculado en la consulta)."""
from conexion.conexionBD import consultar, ejecutar

_ESTADO = ("IF(NOW() <= c.fecha_fin, 'Vigente', 'Expirada') AS estado, "
           "GREATEST(TIMESTAMPDIFF(SECOND, NOW(), c.fecha_fin), 0) AS segundos_restantes")


def crear(id_usuario, clave, minutos):
    return ejecutar("INSERT INTO claves (id_usuario, clave, fecha_inicio, fecha_fin) "
                    "VALUES (%s, %s, NOW(), NOW() + INTERVAL %s MINUTE)",
                    (id_usuario, clave, minutos))[1]


def ultima(id_usuario):
    """La clave más reciente del usuario: es la única que cuenta."""
    return consultar("SELECT c.id_clave, c.clave, c.fecha_inicio, c.fecha_fin, " + _ESTADO + " "
                     "FROM claves c WHERE c.id_usuario = %s "
                     "ORDER BY c.fecha_inicio DESC, c.id_clave DESC LIMIT 1",
                     (id_usuario,), uno=True)


def recientes(limite=20):
    return consultar("SELECT c.id_clave, c.clave, c.fecha_inicio, c.fecha_fin, " + _ESTADO + ", "
                     "u.nombre_usuario, u.apellido_usuario, u.cedula "
                     "FROM claves c JOIN usuarios u ON u.id_usuario = c.id_usuario "
                     "ORDER BY c.id_clave DESC LIMIT %s", (limite,))
