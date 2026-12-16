"""Modelo: tabla usuarios. El trabajo diario es con usuarios activos; los desactivados se
conservan para la auditoría y se pueden reactivar o eliminar."""
from sqlalchemy import and_, delete, func, or_, select

from conexion.conexionBD import Sesion, fila, filas, sesion
from models.entidades import AccesoArea, Rol, Usuario

_COLUMNAS = (Usuario.id_usuario, Usuario.cedula, Usuario.nombre_usuario, Usuario.apellido_usuario,
             Usuario.correo, Usuario.codigo_tarjeta, Usuario.id_rol, Rol.nombre_rol,
             (Usuario.totp_secreto.is_not(None)).label("tiene_autenticador"))


def _todos():
    return select(*_COLUMNAS, Usuario.activo).join(Rol, Rol.id_rol == Usuario.id_rol)


def _base():
    return _todos().where(Usuario.activo == 1)


def listar():
    return filas(Sesion().execute(_base().order_by(Usuario.apellido_usuario, Usuario.nombre_usuario)))


def listar_inactivos():
    return filas(Sesion().execute(_todos().where(Usuario.activo == 0)
                                  .order_by(Usuario.apellido_usuario, Usuario.nombre_usuario)))


def obtener_cualquiera(id_usuario):
    """Activo o desactivado (para reactivar o eliminar)."""
    return fila(Sesion().execute(_todos().where(Usuario.id_usuario == id_usuario)))


def obtener(id_usuario):
    return fila(Sesion().execute(_base().where(Usuario.id_usuario == id_usuario)))


def para_login(cedula):
    """Incluye el hash de la contraseña; solo para verificar el inicio de sesión."""
    return fila(Sesion().execute(
        select(Usuario.id_usuario, Usuario.cedula, Usuario.nombre_usuario, Usuario.apellido_usuario,
               Usuario.password, Usuario.id_rol, Usuario.totp_secreto)
        .where(Usuario.cedula == cedula, Usuario.activo == 1)))


def por_tarjeta(codigo):
    return fila(Sesion().execute(_base().where(Usuario.codigo_tarjeta == codigo)))


def buscar_por_cedula(cedula):
    return filas(Sesion().execute(_base().where(Usuario.cedula == cedula)))


def buscar_por_nombre(palabras):
    """Cada palabra debe aparecer en el nombre o el apellido, en cualquier orden."""
    condiciones = []
    for p in palabras:
        patron = "%" + p.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        condiciones.append(or_(Usuario.nombre_usuario.like(patron, escape="\\"),
                               Usuario.apellido_usuario.like(patron, escape="\\")))
    return filas(Sesion().execute(_base().where(and_(*condiciones))
                                  .order_by(Usuario.apellido_usuario, Usuario.nombre_usuario).limit(50)))


_CAMPOS_UNICOS = {"cedula": Usuario.cedula, "correo": Usuario.correo,
                  "codigo_tarjeta": Usuario.codigo_tarjeta}


def duplicado(campo, valor, excluir_id=0):
    """campo ∈ cedula | correo | codigo_tarjeta (lista cerrada, nunca viene del usuario).
    Revisa también los usuarios desactivados, porque la base exige valores únicos."""
    if campo not in _CAMPOS_UNICOS:
        raise ValueError("campo no permitido")
    return Sesion().scalar(select(Usuario.id_usuario).where(
        _CAMPOS_UNICOS[campo] == valor, Usuario.id_usuario != excluir_id)) is not None


def crear(d):
    with sesion() as s:
        usuario = Usuario(cedula=d["cedula"], nombre_usuario=d["nombre"], apellido_usuario=d["apellido"],
                          correo=d["correo"], codigo_tarjeta=d["tarjeta"] or None,
                          password=d["password"], id_rol=d["id_rol"])
        s.add(usuario)
        s.flush()
        return usuario.id_usuario


def actualizar(id_usuario, d):
    with sesion() as s:
        u = s.get(Usuario, id_usuario)
        if u is None:
            return
        u.cedula, u.nombre_usuario, u.apellido_usuario = d["cedula"], d["nombre"], d["apellido"]
        u.correo, u.codigo_tarjeta, u.id_rol = d["correo"], d["tarjeta"] or None, d["id_rol"]


def cambiar_password(id_usuario, hash_password, motivo=None):
    with sesion() as s:
        u = s.get(Usuario, id_usuario)
        if u is not None:
            u._motivo_password = motivo            # solo para el detalle de la auditoría
            u.password = hash_password


def cedula_de(id_usuario):
    return Sesion().scalar(select(Usuario.cedula).where(Usuario.id_usuario == id_usuario))


def contar_admins():
    return Sesion().scalar(select(func.count()).select_from(Usuario)
                           .where(Usuario.id_rol == 1, Usuario.activo == 1))


def desactivar(id_usuario):
    """Baja lógica: libera la tarjeta, borra el autenticador y quita sus accesos a salas.
    Devuelve 1 si se desactivó, 0 si no existía."""
    with sesion() as s:
        u = s.get(Usuario, id_usuario)
        if u is None or not u.activo:
            return 0
        for acceso in s.scalars(select(AccesoArea).where(AccesoArea.id_usuario == id_usuario)):
            s.delete(acceso)
        u.activo = 0
        u.codigo_tarjeta = None
        u.totp_secreto = None
        u.totp_ultimo_paso = None
        return 1


# ---------------- Autenticador (TOTP) ----------------
def totp_de(id_usuario):
    """(secreto_guardado, ultimo_paso) del usuario activo, o (None, None)."""
    resultado = Sesion().execute(select(Usuario.totp_secreto, Usuario.totp_ultimo_paso)
                                 .where(Usuario.id_usuario == id_usuario, Usuario.activo == 1)).first()
    return (resultado[0], resultado[1]) if resultado else (None, None)


def guardar_totp(id_usuario, secreto_guardado):
    with sesion() as s:
        u = s.get(Usuario, id_usuario)
        if u is not None:
            u.totp_secreto = secreto_guardado
            u.totp_ultimo_paso = None


def marcar_paso_totp(id_usuario, paso):
    """Guarda el último intervalo aceptado. Solo avanza: un código no puede reutilizarse.
    Devuelve True si se marcó (False si otro proceso ya usó ese intervalo)."""
    with sesion() as s:
        resultado = s.execute(
            Usuario.__table__.update()
            .where(Usuario.id_usuario == id_usuario,
                   or_(Usuario.totp_ultimo_paso.is_(None), Usuario.totp_ultimo_paso < paso))
            .values(totp_ultimo_paso=paso))
        return resultado.rowcount == 1


def reactivar(id_usuario):
    with sesion() as s:
        u = s.get(Usuario, id_usuario)
        if u is None or u.activo:
            return 0
        u.activo = 1
        return 1


def eliminar(id_usuario):
    """Borra al usuario. Sus salas, claves e invitaciones se borran con él (ON DELETE CASCADE);
    sus eventos de auditoría se conservan sin el enlace."""
    with sesion() as s:
        return s.execute(delete(Usuario).where(Usuario.id_usuario == id_usuario)).rowcount
