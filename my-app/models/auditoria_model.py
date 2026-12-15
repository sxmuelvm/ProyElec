"""Modelo: consultas SQL de la tabla auditoria (también sirve para límites y notificaciones)."""
from conexion.conexionBD import consultar, ejecutar


def registrar(evento, origen="WEB", id_usuario=None, id_area=None, tarjeta=None):
    ejecutar("INSERT INTO auditoria (id_usuario, id_area, codigo_tarjeta, evento, origen, fecha) "
             "VALUES (%s, %s, %s, %s, %s, NOW())",
             (id_usuario, id_area, tarjeta, evento, origen))


def contar_desde_ultima_clave(id_usuario, evento):
    """Eventos registrados después de generar la clave más reciente del usuario
    (se compara por id de auditoría, que siempre crece, para no depender del segundo exacto)."""
    return consultar(
        "SELECT COUNT(*) AS n FROM auditoria WHERE id_usuario = %s AND evento = %s "
        "AND id_auditoria > COALESCE((SELECT MAX(id_auditoria) FROM auditoria "
        "  WHERE id_usuario = %s AND evento = 'CLAVE_GENERADA'), 0)",
        (id_usuario, evento, id_usuario), uno=True)["n"]


def fallos_login_recientes(id_usuario, minutos):
    """Intentos fallidos en la ventana de bloqueo, contados después del último ingreso correcto."""
    return consultar(
        "SELECT COUNT(*) AS n FROM auditoria WHERE id_usuario = %s AND evento = 'LOGIN_FALLIDO' "
        "AND fecha >= NOW() - INTERVAL %s MINUTE AND fecha > COALESCE(("
        "  SELECT MAX(fecha) FROM auditoria WHERE id_usuario = %s AND evento = 'LOGIN_OK'), "
        "'1000-01-01')", (id_usuario, minutos, id_usuario), uno=True)["n"]


def solicitud_pendiente(id_usuario, minutos):
    """True si el usuario pidió clave hace menos de 'minutos' y el administrador aún no se la generó."""
    return consultar(
        "SELECT 1 FROM auditoria WHERE id_usuario = %s AND evento = 'SOLICITUD_CLAVE' "
        "AND fecha >= NOW() - INTERVAL %s MINUTE AND id_auditoria > COALESCE(("
        "  SELECT MAX(id_auditoria) FROM auditoria WHERE id_usuario = %s AND evento = 'CLAVE_GENERADA'), 0) "
        "LIMIT 1", (id_usuario, minutos, id_usuario), uno=True) is not None


def solicitudes_pendientes():
    """Usuarios que pidieron clave y aún no reciben una nueva después de su solicitud."""
    return consultar(
        "SELECT u.id_usuario, u.cedula, u.nombre_usuario, u.apellido_usuario, "
        "MAX(a.fecha) AS fecha FROM auditoria a JOIN usuarios u ON u.id_usuario = a.id_usuario "
        "WHERE a.evento = 'SOLICITUD_CLAVE' AND NOT EXISTS ("
        "  SELECT 1 FROM claves c WHERE c.id_usuario = a.id_usuario AND c.fecha_inicio >= a.fecha) "
        "GROUP BY u.id_usuario, u.cedula, u.nombre_usuario, u.apellido_usuario "
        "ORDER BY fecha DESC")


def de_usuario(id_usuario, limite=8):
    return consultar("SELECT a.evento, a.fecha, ar.nombre_area FROM auditoria a "
                     "LEFT JOIN area ar ON ar.id_area = a.id_area "
                     "WHERE a.id_usuario = %s AND a.evento IN ('CLAVE_GENERADA', 'ACCESO_CONCEDIDO', "
                     "'SIN_ACCESO', 'CLAVE_INCORRECTA', 'CLAVE_EXPIRADA', 'CLAVE_BLOQUEADA', "
                     "'SOLICITUD_CLAVE') ORDER BY a.id_auditoria DESC LIMIT %s",
                     (id_usuario, limite))


def listar(evento="", texto="", limite=200):
    condiciones, parametros = [], []
    if evento:
        condiciones.append("a.evento = %s")
        parametros.append(evento)
    if texto:
        patron = "%" + texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        condiciones.append("(u.cedula LIKE %s OR u.nombre_usuario LIKE %s "
                           "OR u.apellido_usuario LIKE %s OR a.codigo_tarjeta LIKE %s)")
        parametros += [patron] * 4
    donde = ("WHERE " + " AND ".join(condiciones)) if condiciones else ""
    parametros.append(limite)
    return consultar("SELECT a.id_auditoria, a.fecha, a.evento, a.origen, a.codigo_tarjeta, "
                     "u.cedula, u.nombre_usuario, u.apellido_usuario, ar.nombre_area "
                     "FROM auditoria a LEFT JOIN usuarios u ON u.id_usuario = a.id_usuario "
                     "LEFT JOIN area ar ON ar.id_area = a.id_area "
                     f"{donde} ORDER BY a.id_auditoria DESC LIMIT %s", tuple(parametros))
