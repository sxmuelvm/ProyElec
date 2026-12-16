"""Clases ORM de las tablas. El esquema lo crea database/tecnotech.sql."""
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (BigInteger, CHAR, Date, DateTime, Enum, ForeignKey, Integer, Numeric,
                        SmallInteger, String, func)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

import config


class Base(DeclarativeBase):
    pass


# --- tecnotech ---
class Rol(Base):
    __tablename__ = "rol"
    id_rol: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre_rol: Mapped[str] = mapped_column(String(20), unique=True)


class Area(Base):
    __tablename__ = "area"
    id_area: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre_area: Mapped[str] = mapped_column(String(50), unique=True)
    descripcion_area: Mapped[Optional[str]] = mapped_column(String(150))
    ubicacion_area: Mapped[Optional[str]] = mapped_column(String(100))


class Usuario(Base):
    __tablename__ = "usuarios"
    id_usuario: Mapped[int] = mapped_column(Integer, primary_key=True)
    cedula: Mapped[str] = mapped_column(CHAR(10), unique=True)
    nombre_usuario: Mapped[str] = mapped_column(String(50))
    apellido_usuario: Mapped[str] = mapped_column(String(50))
    correo: Mapped[str] = mapped_column(String(100), unique=True)
    codigo_tarjeta: Mapped[Optional[str]] = mapped_column(String(14), unique=True)
    password: Mapped[str] = mapped_column(String(255))
    id_rol: Mapped[int] = mapped_column(ForeignKey("rol.id_rol"))
    activo: Mapped[bool] = mapped_column(SmallInteger, default=1)
    totp_secreto: Mapped[Optional[str]] = mapped_column(String(255))
    totp_ultimo_paso: Mapped[Optional[int]] = mapped_column(BigInteger)
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    rol: Mapped[Rol] = relationship(lazy="joined")


class ActivacionAutenticador(Base):
    __tablename__ = "activacion_autenticador"
    id_activacion: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_usuario: Mapped[int] = mapped_column(ForeignKey("usuarios.id_usuario", ondelete="CASCADE"))
    ticket_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    secreto: Mapped[Optional[str]] = mapped_column(String(255))
    intentos: Mapped[int] = mapped_column(Integer, default=0)
    creada_en: Mapped[datetime] = mapped_column(DateTime)
    expira: Mapped[datetime] = mapped_column(DateTime)
    entregada_en: Mapped[Optional[datetime]] = mapped_column(DateTime)
    confirmada_en: Mapped[Optional[datetime]] = mapped_column(DateTime)


class AccesoArea(Base):
    __tablename__ = "acceso_area"
    id_acceso_area: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_usuario: Mapped[int] = mapped_column(ForeignKey("usuarios.id_usuario", ondelete="CASCADE"))
    id_area: Mapped[int] = mapped_column(ForeignKey("area.id_area"))
    fecha_desde: Mapped[date] = mapped_column(Date)
    fecha_hasta: Mapped[date] = mapped_column(Date)

    usuario: Mapped[Usuario] = relationship()
    area: Mapped[Area] = relationship()


class Clave(Base):
    __tablename__ = "claves"
    id_clave: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_usuario: Mapped[int] = mapped_column(ForeignKey("usuarios.id_usuario", ondelete="CASCADE"))
    clave: Mapped[str] = mapped_column(CHAR(4))
    fecha_inicio: Mapped[datetime] = mapped_column(DateTime)
    fecha_fin: Mapped[datetime] = mapped_column(DateTime)
    usada_en: Mapped[Optional[datetime]] = mapped_column(DateTime)


class TipoEvento(Base):
    __tablename__ = "tipo_evento"
    codigo: Mapped[str] = mapped_column(String(30), primary_key=True)
    descripcion: Mapped[str] = mapped_column(String(80))
    categoria: Mapped[str] = mapped_column(Enum("SESION", "ACCESO", "CLAVE", "ADMIN", "SISTEMA"))


class Auditoria(Base):
    __tablename__ = "auditoria"
    id_auditoria: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    evento: Mapped[str] = mapped_column(ForeignKey("tipo_evento.codigo"))
    id_usuario: Mapped[Optional[int]] = mapped_column(ForeignKey("usuarios.id_usuario", ondelete="SET NULL"))
    id_actor: Mapped[Optional[int]] = mapped_column(ForeignKey("usuarios.id_usuario", ondelete="SET NULL"))
    id_area: Mapped[Optional[int]] = mapped_column(ForeignKey("area.id_area", ondelete="SET NULL"))
    codigo_tarjeta: Mapped[Optional[str]] = mapped_column(String(20))
    origen: Mapped[str] = mapped_column(Enum("WEB", "RFID", "SISTEMA"))
    ip: Mapped[Optional[str]] = mapped_column(String(45))
    detalle: Mapped[Optional[str]] = mapped_column(String(255))
    fecha: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Configuracion(Base):
    __tablename__ = "configuracion"
    id_configuracion: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    modo_auth: Mapped[str] = mapped_column(Enum("1FA", "2FA_TOTP", "2FA_ADMIN"))
    umbral_alerta: Mapped[Decimal] = mapped_column(Numeric(4, 1))
    intervalo_guardado_seg: Mapped[int] = mapped_column(Integer)


class LecturaAmbiental(Base):
    __tablename__ = "lecturas_ambientales"
    id_lectura: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    temperatura: Mapped[Decimal] = mapped_column(Numeric(4, 1))
    humedad: Mapped[Decimal] = mapped_column(Numeric(4, 1))
    pwm: Mapped[int] = mapped_column(SmallInteger)
    es_alerta: Mapped[bool] = mapped_column(SmallInteger, default=0)
    fecha: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# --- radius (FreeRADIUS) ---
class RadCheck(Base):
    __tablename__ = "radcheck"
    __table_args__ = {"schema": config.RADIUS_DB}
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64))
    attribute: Mapped[str] = mapped_column(String(64))
    op: Mapped[str] = mapped_column(CHAR(2))
    value: Mapped[str] = mapped_column(String(253))


class RadUserGroup(Base):
    __tablename__ = "radusergroup"
    __table_args__ = {"schema": config.RADIUS_DB}
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64))
    groupname: Mapped[str] = mapped_column(String(64))
    priority: Mapped[int] = mapped_column(Integer, default=1)


class RadPostAuth(Base):
    __tablename__ = "radpostauth"
    __table_args__ = {"schema": config.RADIUS_DB}
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64))
    reply: Mapped[str] = mapped_column(String(32))
    authdate: Mapped[datetime] = mapped_column(DateTime)
