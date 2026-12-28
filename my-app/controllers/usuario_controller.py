"""Controlador: CRUD de usuarios, búsqueda por cédula o nombre y registro del autenticador."""
import config
from conexion.conexionBD import sesion
from models import auditoria_model, usuario_model
from seguridad import contrasenas, validaciones
from servicios import radius


def listar():
    return usuario_model.listar()


def obtener(id_usuario):
    return usuario_model.obtener(id_usuario)


def buscar(texto):
    """Devuelve (resultados, mensaje). Detecta sola si es cédula o nombre."""
    modo, valor = validaciones.busqueda(texto)
    if modo == "cedula":
        return usuario_model.buscar_por_cedula(valor), ""
    if modo == "nombre":
        return usuario_model.buscar_por_nombre(valor), ""
    return [], valor


def guardar(formulario, id_usuario=None):
    """Crea o actualiza un usuario. Devuelve (errores, datos_para_volver_a_mostrar)."""
    datos = {
        "cedula": (formulario.get("cedula") or "").strip(),
        "nombre": validaciones.limpiar(formulario.get("nombre_usuario"), 50),
        "apellido": validaciones.limpiar(formulario.get("apellido_usuario"), 50),
        "correo": (formulario.get("correo") or "").strip().lower(),
        "tarjeta": (formulario.get("codigo_tarjeta") or "").strip().upper(),
        "id_rol": formulario.get("id_rol", "2"),
    }
    password = formulario.get("password") or ""
    errores = {}
    excluir = id_usuario or 0

    if not validaciones.cedula(datos["cedula"]):
        errores["cedula"] = "Cédula no válida: revise los 10 dígitos (provincia y dígito verificador)."
    elif usuario_model.duplicado("cedula", datos["cedula"], excluir):
        errores["cedula"] = "Ya existe un usuario (activo o desactivado) con esa cédula."
    if not validaciones.nombre(datos["nombre"]):
        errores["nombre_usuario"] = "Escriba un nombre válido (solo letras)."
    if not validaciones.nombre(datos["apellido"]):
        errores["apellido_usuario"] = "Escriba un apellido válido (solo letras)."
    if not validaciones.correo(datos["correo"]):
        errores["correo"] = "Escriba un correo válido."
    elif usuario_model.duplicado("correo", datos["correo"], excluir):
        errores["correo"] = "Ese correo ya está registrado."
    if datos["tarjeta"]:                                    # la tarjeta es opcional (usuario solo Wi-Fi/web)
        tarjeta = validaciones.tarjeta(datos["tarjeta"])
        longitudes = " o ".join(str(n) for n in config.LONGITUDES_TARJETA)
        if not tarjeta:
            errores["codigo_tarjeta"] = f"El código de tarjeta tiene {longitudes} caracteres hexadecimales (0-9, A-F)."
        elif usuario_model.duplicado("codigo_tarjeta", tarjeta, excluir):
            errores["codigo_tarjeta"] = "Esa tarjeta ya pertenece a otro usuario."
        else:
            datos["tarjeta"] = tarjeta
    if datos["id_rol"] not in ("1", "2"):
        errores["id_rol"] = "Seleccione un rol."
    if id_usuario is None or password:
        motivo = validaciones.error_password(password, datos["cedula"])
        if motivo:
            errores["password"] = motivo
    if id_usuario and datos["id_rol"] == "2":
        actual = usuario_model.obtener(id_usuario)
        if actual and actual["id_rol"] == 1 and usuario_model.contar_admins() <= 1:
            errores["id_rol"] = "Debe quedar al menos un administrador."
    if errores:
        return errores, datos

    datos["id_rol"] = int(datos["id_rol"])
    # Primero se guarda al usuario; el Wi-Fi se sincroniza después (de mejor esfuerzo).
    with sesion():
        if id_usuario:
            cedula_anterior = usuario_model.cedula_de(id_usuario)
            if cedula_anterior is None or usuario_model.obtener(id_usuario) is None:
                return {"general": "El usuario no existe."}, datos
            usuario_model.actualizar(id_usuario, datos)
            if password:
                usuario_model.cambiar_password(id_usuario, contrasenas.generar(password))
            sincronizar = (datos["cedula"], datos["id_rol"], password or None, cedula_anterior)
        else:
            datos["password"] = contrasenas.generar(password)
            usuario_model.crear(datos)
            datos.pop("password")
            sincronizar = (datos["cedula"], datos["id_rol"], password, None)
    radius.guardar_usuario(*sincronizar)
    return {}, datos


def listar_inactivos():
    return usuario_model.listar_inactivos()


def desactivar(id_usuario, id_sesion):
    """Baja lógica: conserva su historial. Devuelve None si se desactivó o el motivo por el que no."""
    if id_usuario == id_sesion:
        return "No puede desactivar su propio usuario."
    usuario = usuario_model.obtener(id_usuario)
    if usuario is None:
        return "El usuario no existe."
    if usuario["id_rol"] == 1 and usuario_model.contar_admins() <= 1:
        return "Debe quedar al menos un administrador."
    with sesion():
        usuario_model.desactivar(id_usuario)
    radius.eliminar_usuario(usuario["cedula"])
    return None


def reactivar(id_usuario):
    """Vuelve a habilitar a un usuario desactivado. Devuelve None o el motivo del error."""
    usuario = usuario_model.obtener_cualquiera(id_usuario)
    if usuario is None or usuario["activo"]:
        return "El usuario no existe o ya está activo."
    with sesion():
        usuario_model.reactivar(id_usuario)
    radius.guardar_usuario(usuario["cedula"], usuario["id_rol"])   # el Wi-Fi vuelve con una contraseña nueva
    return None


def eliminar(id_usuario, id_sesion):
    """Borra al usuario para siempre. Devuelve None o el motivo por el que no se puede."""
    if id_usuario == id_sesion:
        return "No puede eliminar su propio usuario."
    usuario = usuario_model.obtener_cualquiera(id_usuario)
    if usuario is None:
        return "El usuario no existe."
    if usuario["activo"] and usuario["id_rol"] == 1 and usuario_model.contar_admins() <= 1:
        return "Debe quedar al menos un administrador."
    with sesion():
        auditoria_model.registrar("USUARIO_ELIMINADO", "WEB", detalle=(
            f'{usuario["nombre_usuario"]} {usuario["apellido_usuario"]} · cédula {usuario["cedula"]}'))
        usuario_model.eliminar(id_usuario)
    radius.eliminar_usuario(usuario["cedula"])
    return None
