"""Auditoría automática: registra quién crea, cambia o borra
usuarios, salas, accesos y configuración. Nunca guarda contraseñas ni semillas."""
from sqlalchemy import event, insert, inspect

import config
from models.entidades import AccesoArea, ActivacionAutenticador, Area, Auditoria, Configuracion, Usuario

# Campos que se muestran en el detalle (sin contraseña ni datos del autenticador)
_CAMPOS_USUARIO = {"cedula": "cédula", "nombre_usuario": "nombre", "apellido_usuario": "apellido",
                   "correo": "correo", "codigo_tarjeta": "tarjeta", "id_rol": "rol"}
_CAMPOS_AREA = {"nombre_area": "nombre", "descripcion_area": "descripción", "ubicacion_area": "ubicación"}
_CAMPOS_ACCESO = {"fecha_desde": "desde", "fecha_hasta": "hasta"}
_CAMPOS_CONFIG = {"modo_auth": "modo", "umbral_alerta": "umbral °C", "intervalo_guardado_seg": "intervalo s"}
_ROLES = {1: "admin", 2: "usuario"}


def _contexto():
    from models.auditoria_model import contexto
    ip, actor = contexto()
    return ip, actor, "WEB" if ip is not None else "SISTEMA"


def _escribir(conexion, evento, detalle=None, **datos):
    ip, actor, origen = _contexto()
    conexion.execute(insert(Auditoria.__table__).values(
        evento=evento, origen=origen, ip=ip, id_actor=actor,
        detalle=(detalle[:255] if detalle else None), **datos))


def _texto(campo, valor):
    if valor is None or valor == "":
        return "—"
    if campo == "id_rol":
        return _ROLES.get(valor, str(valor))
    return str(valor)


def _cambios(objetivo, campos):
    """{campo: (antes, despues)} de los atributos modificados."""
    estado = inspect(objetivo)
    cambios = {}
    for campo in campos:
        historia = estado.attrs[campo].history
        if historia.has_changes():
            antes = historia.deleted[0] if historia.deleted else None
            despues = historia.added[0] if historia.added else None
            if antes != despues:
                cambios[campo] = (antes, despues)
    return cambios


def _describir(cambios, nombres):
    return "; ".join(f"{nombres[c]}: {_texto(c, a)} → {_texto(c, d)}" for c, (a, d) in cambios.items())


# --- usuarios ---
@event.listens_for(Usuario, "after_insert")
def _usuario_creado(_mapper, conexion, u):
    _escribir(conexion, "USUARIO_CREADO", id_usuario=u.id_usuario,
              detalle=f"{u.nombre_usuario} {u.apellido_usuario} · rol {_ROLES.get(u.id_rol, u.id_rol)}")


@event.listens_for(Usuario, "after_update")
def _usuario_modificado(_mapper, conexion, u):
    activo = _cambios(u, ("activo",))
    if activo and not activo["activo"][1]:
        _escribir(conexion, "USUARIO_DESACTIVADO", id_usuario=u.id_usuario,
                  detalle=f"{u.nombre_usuario} {u.apellido_usuario}")
    elif activo:
        _escribir(conexion, "USUARIO_REACTIVADO", id_usuario=u.id_usuario,
                  detalle=f"{u.nombre_usuario} {u.apellido_usuario}")
    else:
        cambios = _cambios(u, _CAMPOS_USUARIO)
        if cambios:
            _escribir(conexion, "USUARIO_MODIFICADO", id_usuario=u.id_usuario,
                      detalle=_describir(cambios, _CAMPOS_USUARIO))
    if _cambios(u, ("password",)):
        _escribir(conexion, "PASSWORD_CAMBIADA", id_usuario=u.id_usuario,
                  detalle=getattr(u, "_motivo_password", None))
    secreto = _cambios(u, ("totp_secreto",))
    if secreto and secreto["totp_secreto"][1]:
        _escribir(conexion, "AUTENTICADOR_ACTIVADO", id_usuario=u.id_usuario)
    elif secreto and u.activo and not activo:               # al desactivar al usuario no se repite
        _escribir(conexion, "AUTENTICADOR_DESACTIVADO", id_usuario=u.id_usuario)


@event.listens_for(ActivacionAutenticador, "after_insert")
def _invitacion_creada(_mapper, conexion, a):
    _escribir(conexion, "AUTENTICADOR_INVITACION", id_usuario=a.id_usuario,
              detalle=f"Código QR válido {config.ACTIVACION_MIN} minutos")


# --- salas ---
@event.listens_for(Area, "after_insert")
def _sala_creada(_mapper, conexion, a):
    _escribir(conexion, "SALA_CREADA", id_area=a.id_area, detalle=a.nombre_area)


@event.listens_for(Area, "after_update")
def _sala_modificada(_mapper, conexion, a):
    cambios = _cambios(a, _CAMPOS_AREA)
    if cambios:
        _escribir(conexion, "SALA_MODIFICADA", id_area=a.id_area, detalle=_describir(cambios, _CAMPOS_AREA))


@event.listens_for(Area, "after_delete")
def _sala_eliminada(_mapper, conexion, a):
    # La sala ya no existe: se guarda su nombre en el detalle (id_area queda vacío).
    _escribir(conexion, "SALA_ELIMINADA", detalle=f"{a.nombre_area} (id {a.id_area})")


# --- accesos ---
@event.listens_for(AccesoArea, "after_insert")
def _acceso_asignado(_mapper, conexion, a):
    _escribir(conexion, "ACCESO_ASIGNADO", id_usuario=a.id_usuario, id_area=a.id_area,
              detalle=f"del {a.fecha_desde:%d/%m/%Y} al {a.fecha_hasta:%d/%m/%Y}")


@event.listens_for(AccesoArea, "after_update")
def _acceso_modificado(_mapper, conexion, a):
    cambios = _cambios(a, _CAMPOS_ACCESO)
    if cambios:
        _escribir(conexion, "ACCESO_MODIFICADO", id_usuario=a.id_usuario, id_area=a.id_area,
                  detalle=_describir(cambios, _CAMPOS_ACCESO))


@event.listens_for(AccesoArea, "after_delete")
def _acceso_eliminado(_mapper, conexion, a):
    _escribir(conexion, "ACCESO_ELIMINADO", id_usuario=a.id_usuario, id_area=a.id_area)


# --- configuración ---
@event.listens_for(Configuracion, "after_update")
def _configuracion_cambiada(_mapper, conexion, c):
    cambios = _cambios(c, _CAMPOS_CONFIG)
    if cambios:
        _escribir(conexion, "CONFIG_CAMBIADA", detalle=_describir(cambios, _CAMPOS_CONFIG))
