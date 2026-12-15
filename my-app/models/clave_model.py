"""Modelo: tabla claves (códigos del administrador, modo 2FA_ADMIN).
El estado Vigente / Expirada / Usada se calcula en la consulta, no se guarda."""
from sqlalchemy import case, func, select, text, update

from conexion.conexionBD import Sesion, fila, filas, sesion
from models.entidades import Clave, Usuario

_ESTADO = case((Clave.usada_en.is_not(None), "Usada"),
               (func.now() <= Clave.fecha_fin, "Vigente"),
               else_="Expirada").label("estado")
_SEGUNDOS = func.greatest(func.timestampdiff(text("SECOND"), func.now(), Clave.fecha_fin), 0) \
    .label("segundos_restantes")
_COLUMNAS = (Clave.id_clave, Clave.clave, Clave.fecha_inicio, Clave.fecha_fin, Clave.usada_en,
             _ESTADO, _SEGUNDOS)


def crear(id_usuario, clave, minutos):
    with sesion() as s:
        nueva = Clave(id_usuario=id_usuario, clave=clave, fecha_inicio=func.now(),
                      fecha_fin=func.timestampadd(text("MINUTE"), int(minutos), func.now()))
        s.add(nueva)
        s.flush()
        return nueva.id_clave


def ultima(id_usuario):
    """La clave más reciente del usuario: es la única que cuenta."""
    return fila(Sesion().execute(
        select(*_COLUMNAS).where(Clave.id_usuario == id_usuario)
        .order_by(Clave.fecha_inicio.desc(), Clave.id_clave.desc()).limit(1)))


def marcar_usada(id_clave):
    """Un solo uso: solo marca la clave si nadie la usó antes. Devuelve True si se marcó."""
    with sesion() as s:
        resultado = s.execute(update(Clave).where(Clave.id_clave == id_clave, Clave.usada_en.is_(None))
                              .values(usada_en=func.now()))
        return resultado.rowcount == 1


def recientes(limite=20):
    return filas(Sesion().execute(
        select(*_COLUMNAS, Usuario.nombre_usuario, Usuario.apellido_usuario, Usuario.cedula)
        .join(Usuario, Usuario.id_usuario == Clave.id_usuario)
        .order_by(Clave.id_clave.desc()).limit(limite)))
