"""Modelo: tabla auditoria (también sirve para límites, bloqueos y notificaciones)."""
from sqlalchemy import and_, exists, func, insert, or_, select, text
from sqlalchemy.orm import aliased

from conexion.conexionBD import Sesion, fila, filas, sesion
from models.entidades import Area, Auditoria, Clave, TipoEvento, Usuario


def contexto():
    """(ip, id_actor) de la petición web en curso; (None, None) fuera de una petición."""
    try:
        from flask import has_request_context, request, session
    except ImportError:                                   # pragma: no cover
        return None, None
    if not has_request_context():
        return None, None
    return request.remote_addr, session.get("id_usuario")


def registrar(evento, origen="WEB", id_usuario=None, id_area=None, tarjeta=None, detalle=None,
              id_actor=None):
    """Inserta un evento. La IP y el actor se toman de la petición web si existe."""
    ip, actor = contexto()
    with sesion() as s:
        s.execute(insert(Auditoria).values(
            evento=evento, origen=origen, id_usuario=id_usuario, id_area=id_area,
            codigo_tarjeta=tarjeta, detalle=(detalle or None) and detalle[:255],
            ip=ip, id_actor=id_actor if id_actor is not None else actor))


def _hace_minutos(minutos):
    """NOW() - minutos, calculado por la base (misma zona horaria que las fechas guardadas)."""
    return func.timestampadd(text("MINUTE"), -int(minutos), func.now())


def _ultimo_id(id_usuario, evento):
    return (select(func.coalesce(func.max(Auditoria.id_auditoria), 0))
            .where(Auditoria.id_usuario == id_usuario, Auditoria.evento == evento)
            .scalar_subquery())


def contar_desde_ultima_clave(id_usuario, evento):
    """Eventos registrados después de generar la clave más reciente del usuario
    (se compara por id de auditoría, que siempre crece, para no depender del segundo exacto)."""
    return Sesion().scalar(
        select(func.count()).select_from(Auditoria).where(
            Auditoria.id_usuario == id_usuario, Auditoria.evento == evento,
            Auditoria.id_auditoria > _ultimo_id(id_usuario, "CLAVE_GENERADA")))


def fallos_login_recientes(id_usuario, minutos):
    """Contraseñas o códigos 2FA fallidos en la ventana de bloqueo, contados después del
    último ingreso correcto."""
    return Sesion().scalar(
        select(func.count()).select_from(Auditoria).where(
            Auditoria.id_usuario == id_usuario,
            Auditoria.evento.in_(("LOGIN_FALLIDO", "LOGIN_2FA_FALLIDO")),
            Auditoria.fecha >= _hace_minutos(minutos),
            Auditoria.id_auditoria > _ultimo_id(id_usuario, "LOGIN_OK")))


def fallos_totp_recientes(id_usuario, minutos):
    """Códigos del autenticador fallidos en la ventana de bloqueo, después del último acceso."""
    return Sesion().scalar(
        select(func.count()).select_from(Auditoria).where(
            Auditoria.id_usuario == id_usuario, Auditoria.evento == "TOTP_INCORRECTO",
            Auditoria.fecha >= _hace_minutos(minutos),
            Auditoria.id_auditoria > _ultimo_id(id_usuario, "ACCESO_CONCEDIDO")))


def solicitud_pendiente(id_usuario, minutos):
    """True si el usuario pidió clave hace menos de 'minutos' y el administrador aún no se la generó."""
    return Sesion().scalar(
        select(func.count()).select_from(Auditoria).where(
            Auditoria.id_usuario == id_usuario, Auditoria.evento == "SOLICITUD_CLAVE",
            Auditoria.fecha >= _hace_minutos(minutos),
            Auditoria.id_auditoria > _ultimo_id(id_usuario, "CLAVE_GENERADA"))) > 0


def solicitudes_pendientes():
    """Usuarios activos que pidieron clave y aún no reciben una nueva después de su solicitud."""
    hay_clave_nueva = exists().where(Clave.id_usuario == Auditoria.id_usuario,
                                     Clave.fecha_inicio >= Auditoria.fecha)
    consulta = (select(Usuario.id_usuario, Usuario.cedula, Usuario.nombre_usuario,
                       Usuario.apellido_usuario, func.max(Auditoria.fecha).label("fecha"))
                .join(Usuario, Usuario.id_usuario == Auditoria.id_usuario)
                .where(Auditoria.evento == "SOLICITUD_CLAVE", Usuario.activo == 1, ~hay_clave_nueva)
                .group_by(Usuario.id_usuario, Usuario.cedula, Usuario.nombre_usuario,
                          Usuario.apellido_usuario)
                .order_by(text("fecha DESC")))
    return filas(Sesion().execute(consulta))


EVENTOS_USUARIO = ("CLAVE_GENERADA", "ACCESO_CONCEDIDO", "SIN_ACCESO", "CLAVE_INCORRECTA",
                   "CLAVE_EXPIRADA", "CLAVE_BLOQUEADA", "SOLICITUD_CLAVE", "TOTP_INCORRECTO",
                   "TOTP_BLOQUEADO", "TIEMPO_AGOTADO")


def de_usuario(id_usuario, limite=8):
    consulta = (select(Auditoria.evento, Auditoria.fecha, Auditoria.origen, Area.nombre_area)
                .outerjoin(Area, Area.id_area == Auditoria.id_area)
                .where(Auditoria.id_usuario == id_usuario, Auditoria.evento.in_(EVENTOS_USUARIO))
                .order_by(Auditoria.id_auditoria.desc()).limit(limite))
    return filas(Sesion().execute(consulta))


def tipos_evento():
    """Catálogo de eventos: [{codigo, descripcion, categoria}] ordenado por categoría."""
    return filas(Sesion().execute(
        select(TipoEvento.codigo, TipoEvento.descripcion, TipoEvento.categoria)
        .order_by(TipoEvento.categoria, TipoEvento.descripcion)))


def _escapar_like(texto):
    return "%" + texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def listar(evento="", texto="", limite=200, origen=""):
    actor = aliased(Usuario)
    consulta = (select(Auditoria.id_auditoria, Auditoria.fecha, Auditoria.evento, Auditoria.origen,
                       Auditoria.codigo_tarjeta, Auditoria.ip, Auditoria.detalle,
                       TipoEvento.descripcion.label("descripcion"),
                       Usuario.cedula, Usuario.nombre_usuario, Usuario.apellido_usuario,
                       actor.nombre_usuario.label("actor_nombre"),
                       actor.apellido_usuario.label("actor_apellido"),
                       Area.nombre_area)
                .join(TipoEvento, TipoEvento.codigo == Auditoria.evento)
                .outerjoin(Usuario, Usuario.id_usuario == Auditoria.id_usuario)
                .outerjoin(actor, actor.id_usuario == Auditoria.id_actor)
                .outerjoin(Area, Area.id_area == Auditoria.id_area))
    if evento:
        consulta = consulta.where(Auditoria.evento == evento)
    if origen:
        consulta = consulta.where(Auditoria.origen == origen)
    if texto:
        patron = _escapar_like(texto)
        consulta = consulta.where(or_(Usuario.cedula.like(patron, escape="\\"),
                                      Usuario.nombre_usuario.like(patron, escape="\\"),
                                      Usuario.apellido_usuario.like(patron, escape="\\"),
                                      Auditoria.codigo_tarjeta.like(patron, escape="\\")))
    consulta = consulta.order_by(Auditoria.id_auditoria.desc()).limit(limite)
    return filas(Sesion().execute(consulta))


def ultimo_de(evento):
    return fila(Sesion().execute(
        select(Auditoria.fecha, Auditoria.detalle).where(Auditoria.evento == evento)
        .order_by(Auditoria.id_auditoria.desc()).limit(1)))
