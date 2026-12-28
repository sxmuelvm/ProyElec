"""Modelo: tabla acceso_area (usuario / sala / fechas)."""
from sqlalchemy import case, func, select

from conexion.conexionBD import Sesion, filas, sesion
from models.entidades import AccesoArea, Area, Usuario

_ESTADO = case((func.curdate() < AccesoArea.fecha_desde, "Programado"),
               (func.curdate() > AccesoArea.fecha_hasta, "Vencido"),
               else_="Vigente").label("estado")


def listar():
    consulta = (select(AccesoArea.id_acceso_area, AccesoArea.id_usuario, AccesoArea.id_area,
                       Usuario.cedula, Usuario.nombre_usuario, Usuario.apellido_usuario,
                       Area.nombre_area, AccesoArea.fecha_desde, AccesoArea.fecha_hasta, _ESTADO)
                .join(Usuario, Usuario.id_usuario == AccesoArea.id_usuario)
                .join(Area, Area.id_area == AccesoArea.id_area)
                .where(Usuario.activo == 1)
                .order_by(Usuario.apellido_usuario, Usuario.nombre_usuario))
    return filas(Sesion().execute(consulta))


def de_usuario(id_usuario):
    """Salas asignadas al usuario (puede tener una o varias)."""
    consulta = (select(AccesoArea.id_area, Area.nombre_area, AccesoArea.fecha_desde,
                       AccesoArea.fecha_hasta, _ESTADO)
                .join(Area, Area.id_area == AccesoArea.id_area)
                .where(AccesoArea.id_usuario == id_usuario).order_by(Area.id_area))
    return filas(Sesion().execute(consulta))


def permiso_vigente(id_usuario, id_area):
    return Sesion().scalar(
        select(AccesoArea.id_acceso_area).where(
            AccesoArea.id_usuario == id_usuario, AccesoArea.id_area == id_area,
            func.curdate().between(AccesoArea.fecha_desde, AccesoArea.fecha_hasta))) is not None


def asignar(id_usuario, id_area, desde, hasta):
    """Da acceso a la sala; si el usuario ya la tenía, solo actualiza las fechas
    (la tabla no permite la misma sala dos veces para el mismo usuario)."""
    with sesion() as s:
        acceso = s.scalar(select(AccesoArea).where(AccesoArea.id_usuario == id_usuario,
                                                   AccesoArea.id_area == id_area))
        if acceso is None:
            s.add(AccesoArea(id_usuario=id_usuario, id_area=id_area, fecha_desde=desde, fecha_hasta=hasta))
        else:
            acceso.fecha_desde, acceso.fecha_hasta = desde, hasta


def eliminar(id_acceso):
    with sesion() as s:
        acceso = s.get(AccesoArea, id_acceso)
        if acceso is None:
            return 0
        s.delete(acceso)
        return 1


def obtener(id_acceso):
    """Un acceso por id, con usuario y sala, para el formulario de edición."""
    consulta = (select(AccesoArea.id_acceso_area, AccesoArea.id_usuario, AccesoArea.id_area,
                       Usuario.cedula, Usuario.nombre_usuario, Usuario.apellido_usuario,
                       Area.nombre_area, AccesoArea.fecha_desde, AccesoArea.fecha_hasta, _ESTADO)
                .join(Usuario, Usuario.id_usuario == AccesoArea.id_usuario)
                .join(Area, Area.id_area == AccesoArea.id_area)
                .where(AccesoArea.id_acceso_area == id_acceso))
    resultado = filas(Sesion().execute(consulta))
    return resultado[0] if resultado else None


def editar(id_acceso, desde, hasta):
    """Cambia solo el período de un acceso existente."""
    with sesion() as s:
        acceso = s.get(AccesoArea, id_acceso)
        if acceso is None:
            return 0
        acceso.fecha_desde, acceso.fecha_hasta = desde, hasta
        return 1
