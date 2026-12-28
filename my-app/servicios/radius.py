"""Copia los usuarios a la base de FreeRADIUS para el Wi-Fi.
Usuario = cédula; contraseña = la misma, guardada como NT-Password (lo que pide PEAP)."""
import logging

from Crypto.Hash import MD4                     # pycryptodome (hashlib ya no trae MD4 en OpenSSL 3)
from sqlalchemy import delete, func, select, update

import config
from conexion.conexionBD import Sesion, filas, sesion
from models.entidades import RadCheck, RadPostAuth, RadUserGroup

log = logging.getLogger(__name__)
GRUPOS = {1: "administradores", 2: "usuarios"}


def activo():
    return config.RADIUS_SINCRONIZAR


def nt_password(password):
    return MD4.new(password.encode("utf-16-le")).hexdigest().upper()


def guardar_usuario(cedula, id_rol, password=None, cedula_anterior=None):
    """Crea o actualiza las credenciales Wi-Fi. password=None conserva la contraseña actual."""
    if not activo():
        return
    with sesion() as s:
        if cedula_anterior and cedula_anterior != cedula:
            s.execute(update(RadCheck).where(RadCheck.username == cedula_anterior).values(username=cedula))
            s.execute(update(RadUserGroup).where(RadUserGroup.username == cedula_anterior)
                      .values(username=cedula))
        if password is not None:
            s.execute(delete(RadCheck).where(RadCheck.username == cedula,
                                             RadCheck.attribute.in_(("NT-Password", "Cleartext-Password"))))
            s.add(RadCheck(username=cedula, attribute="NT-Password", op=":=", value=nt_password(password)))
        s.execute(delete(RadUserGroup).where(RadUserGroup.username == cedula))
        s.add(RadUserGroup(username=cedula, groupname=GRUPOS.get(id_rol, "usuarios"), priority=1))


def eliminar_usuario(cedula):
    """Quita el acceso Wi-Fi (al desactivar el usuario)."""
    if not activo() or not cedula:
        return
    with sesion() as s:
        s.execute(delete(RadCheck).where(RadCheck.username == cedula))
        s.execute(delete(RadUserGroup).where(RadUserGroup.username == cedula))


def intentos_recientes(limite=50):
    """Últimos intentos de conexión Wi-Fi registrados por FreeRADIUS (sin contraseñas)."""
    if not activo():
        return []
    try:
        return filas(Sesion().execute(
            select(RadPostAuth.username, RadPostAuth.reply, RadPostAuth.authdate)
            .order_by(RadPostAuth.id.desc()).limit(limite)))
    except Exception:                              # base radius no disponible
        log.exception("no se pudo leer radpostauth")
        Sesion().rollback()
        return []


# ---- Cuentas que solo tienen Wi-Fi (viven únicamente en la base RADIUS) ----
GRUPO_RED = "invitados"


def es_cuenta_red(username):
    """True si el username es una cuenta de red (grupo invitados)."""
    grupo = Sesion().scalar(select(RadUserGroup.groupname).where(RadUserGroup.username == username))
    return grupo == GRUPO_RED


def es_usuario_sistema(username):
    """True si el username existe pero es de un usuario del sistema (no cuenta de red)."""
    grupo = Sesion().scalar(select(RadUserGroup.groupname).where(RadUserGroup.username == username))
    return grupo is not None and grupo != GRUPO_RED


def existe_usuario(username):
    return Sesion().scalar(select(RadCheck.username).where(RadCheck.username == username)) is not None


def listar_cuentas_red():
    """Lista TODAS las cuentas del servidor RADIUS (usuarios del sistema e invitados)."""
    if not activo():
        return []
    try:
        return filas(Sesion().execute(
            select(RadCheck.username, RadUserGroup.groupname)
            .outerjoin(RadUserGroup, RadUserGroup.username == RadCheck.username)
            .where(RadCheck.attribute == "NT-Password")
            .order_by(RadUserGroup.groupname, RadCheck.username)))
    except Exception:
        log.exception("no se pudo leer las cuentas de red")
        Sesion().rollback()
        return []


def crear_cuenta_red(username, password):
    """Crea una cuenta con acceso solo al Wi-Fi, en la base RADIUS."""
    with sesion() as s:
        s.add(RadCheck(username=username, attribute="NT-Password", op=":=", value=nt_password(password)))
        s.add(RadUserGroup(username=username, groupname=GRUPO_RED, priority=1))


def cambiar_clave_red(username, password):
    """Cambia la contraseña de una cuenta de red."""
    with sesion() as s:
        s.execute(delete(RadCheck).where(RadCheck.username == username,
                                         RadCheck.attribute.in_(("NT-Password", "Cleartext-Password"))))
        s.add(RadCheck(username=username, attribute="NT-Password", op=":=", value=nt_password(password)))


def eliminar_cuenta_red(username):
    """Elimina una cuenta de red. Nunca toca a los usuarios del sistema."""
    with sesion() as s:
        grupo = s.scalar(select(RadUserGroup.groupname).where(RadUserGroup.username == username))
        if grupo != GRUPO_RED:
            return 0
        s.execute(delete(RadCheck).where(RadCheck.username == username))
        s.execute(delete(RadUserGroup).where(RadUserGroup.username == username))
        return 1
