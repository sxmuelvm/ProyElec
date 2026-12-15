"""Modelo: consultas SQL de la tabla usuarios."""
from conexion.conexionBD import consultar, ejecutar

_CAMPOS = ("u.id_usuario, u.cedula, u.nombre_usuario, u.apellido_usuario, u.correo, "
           "u.codigo_tarjeta, u.id_rol, r.nombre_rol")
_BASE = f"SELECT {_CAMPOS} FROM usuarios u JOIN rol r ON r.id_rol = u.id_rol"


def listar():
    return consultar(f"{_BASE} ORDER BY u.apellido_usuario, u.nombre_usuario")


def obtener(id_usuario):
    return consultar(f"{_BASE} WHERE u.id_usuario = %s", (id_usuario,), uno=True)


def para_login(cedula):
    """Incluye el hash de la contraseña; solo para verificar el inicio de sesión."""
    return consultar("SELECT id_usuario, cedula, nombre_usuario, apellido_usuario, password, id_rol "
                     "FROM usuarios WHERE cedula = %s", (cedula,), uno=True)


def por_tarjeta(codigo):
    return consultar(f"{_BASE} WHERE u.codigo_tarjeta = %s", (codigo,), uno=True)


def buscar_por_cedula(cedula):
    return consultar(f"{_BASE} WHERE u.cedula = %s", (cedula,))


def buscar_por_nombre(palabras):
    """Cada palabra debe aparecer en el nombre o el apellido, en cualquier orden."""
    condiciones = " AND ".join(
        ["(u.nombre_usuario LIKE %s OR u.apellido_usuario LIKE %s)"] * len(palabras))
    parametros = []
    for p in palabras:
        patron = "%" + p.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        parametros += [patron, patron]
    return consultar(f"{_BASE} WHERE {condiciones} "
                     "ORDER BY u.apellido_usuario, u.nombre_usuario LIMIT 50", tuple(parametros))


def duplicado(campo, valor, excluir_id=0):
    """campo ∈ cedula | correo | codigo_tarjeta (lista cerrada, nunca viene del usuario)."""
    if campo not in ("cedula", "correo", "codigo_tarjeta"):
        raise ValueError("campo no permitido")
    return consultar(f"SELECT 1 FROM usuarios WHERE {campo} = %s AND id_usuario <> %s",
                     (valor, excluir_id), uno=True) is not None


def crear(d):
    return ejecutar("INSERT INTO usuarios (cedula, nombre_usuario, apellido_usuario, correo, "
                    "codigo_tarjeta, password, id_rol) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (d["cedula"], d["nombre"], d["apellido"], d["correo"],
                     d["tarjeta"], d["password"], d["id_rol"]))[1]


def actualizar(id_usuario, d):
    ejecutar("UPDATE usuarios SET cedula = %s, nombre_usuario = %s, apellido_usuario = %s, "
             "correo = %s, codigo_tarjeta = %s, id_rol = %s WHERE id_usuario = %s",
             (d["cedula"], d["nombre"], d["apellido"], d["correo"],
              d["tarjeta"], d["id_rol"], id_usuario))


def cambiar_password(id_usuario, hash_password):
    ejecutar("UPDATE usuarios SET password = %s WHERE id_usuario = %s",
             (hash_password, id_usuario))


def contar_admins():
    return consultar("SELECT COUNT(*) AS n FROM usuarios WHERE id_rol = 1", uno=True)["n"]


def eliminar(id_usuario):
    return ejecutar("DELETE FROM usuarios WHERE id_usuario = %s", (id_usuario,))[0]
