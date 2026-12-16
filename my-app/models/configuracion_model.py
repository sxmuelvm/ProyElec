"""Modelo: tabla configuracion (una sola fila, id = 1)."""
from sqlalchemy import select

from conexion.conexionBD import Sesion, fila, sesion
from models.entidades import Configuracion


def obtener():
    """{modo_auth, umbral_alerta, intervalo_guardado_seg}."""
    datos = fila(Sesion().execute(
        select(Configuracion.modo_auth, Configuracion.umbral_alerta, Configuracion.intervalo_guardado_seg)
        .where(Configuracion.id_configuracion == 1)))
    if datos is None:
        raise RuntimeError("Falta la fila de configuración: ejecute database/tecnotech.sql.")
    datos["umbral_alerta"] = float(datos["umbral_alerta"])
    return datos


def actualizar(modo_auth, umbral_alerta, intervalo_guardado_seg):
    with sesion() as s:
        c = s.get(Configuracion, 1)
        c.modo_auth = modo_auth
        c.umbral_alerta = umbral_alerta
        c.intervalo_guardado_seg = intervalo_guardado_seg
