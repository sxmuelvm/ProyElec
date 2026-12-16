"""Modelo: tabla activacion_autenticador (invitaciones del código QR).
Estados: pendiente -> entregada (la llave llegó al teléfono) -> confirmada (el usuario la probó)."""
from sqlalchemy import func, select, text, update

from conexion.conexionBD import Sesion, fila, sesion
from models.entidades import ActivacionAutenticador as Activacion, Usuario

_VIGENTE = (func.now() < Activacion.expira).label("vigente")


def crear(id_usuario, ticket_hash, secreto_guardado, minutos):
    """Nueva invitación. Las anteriores del usuario que no se confirmaron dejan de valer."""
    with sesion() as s:
        anular_pendientes(id_usuario)
        s.add(Activacion(id_usuario=id_usuario, ticket_hash=ticket_hash, secreto=secreto_guardado,
                         creada_en=func.now(),
                         expira=func.timestampadd(text("MINUTE"), int(minutos), func.now())))


def buscar(ticket_hash):
    return fila(Sesion().execute(
        select(Activacion.id_activacion, Activacion.id_usuario, Activacion.secreto, Activacion.intentos,
               Activacion.entregada_en, Activacion.confirmada_en, _VIGENTE)
        .where(Activacion.ticket_hash == ticket_hash)))


def sumar_intento(id_activacion, maximo):
    """Cuenta un fallo; al llegar al máximo la invitación se anula. Devuelve los intentos que quedan."""
    with sesion() as s:
        a = s.get(Activacion, id_activacion)
        a.intentos += 1
        if a.intentos >= maximo:
            a.expira = func.now()
            a.secreto = None
        return max(0, maximo - a.intentos)


def marcar_entregada(id_activacion, minutos):
    """Un solo uso: la llave se entrega una vez. Da unos minutos más para confirmar.
    Devuelve True si se marcó (False si ya se había entregado)."""
    with sesion() as s:
        resultado = s.execute(
            update(Activacion)
            .where(Activacion.id_activacion == id_activacion, Activacion.entregada_en.is_(None))
            .values(entregada_en=func.now(),
                    expira=func.timestampadd(text("MINUTE"), int(minutos), func.now())))
        return resultado.rowcount == 1


def confirmar(id_activacion, id_usuario, secreto_guardado):
    """Activa la llave en el usuario (reemplaza la anterior) y cierra la invitación."""
    with sesion() as s:
        cerrada = s.execute(
            update(Activacion)
            .where(Activacion.id_activacion == id_activacion, Activacion.confirmada_en.is_(None))
            .values(confirmada_en=func.now(), secreto=None))
        if cerrada.rowcount != 1:
            return False
        u = s.get(Usuario, id_usuario)
        u.totp_secreto = secreto_guardado
        u.totp_ultimo_paso = None
        return True


def anular_pendientes(id_usuario):
    """Ningún código QR pendiente del usuario sigue sirviendo."""
    with sesion() as s:
        s.execute(update(Activacion)
                  .where(Activacion.id_usuario == id_usuario, Activacion.confirmada_en.is_(None),
                         Activacion.expira > func.now())
                  .values(expira=func.now(), secreto=None))
