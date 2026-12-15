"""Sincronización de credenciales Wi-Fi con la base de FreeRADIUS (rlm_sql).

Usuario Wi-Fi = cédula. Contraseña Wi-Fi = la misma de la aplicación, guardada como
NT-Password (MD4 de la contraseña en UTF-16LE), porque el Wi-Fi empresarial usa PEAP-MSCHAPv2,
que no admite bcrypt. La aplicación conserva su propio hash bcrypt.

Se ejecuta dentro de la misma transacción que el cambio del usuario: si algo falla, no se
guarda nada en ninguna de las dos bases. Se activa con RADIUS_SINCRONIZAR=1 en el .env.
"""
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
