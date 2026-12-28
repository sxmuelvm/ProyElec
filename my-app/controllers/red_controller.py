"""Controlador: cuentas que solo tienen acceso Wi-Fi (viven únicamente en la base RADIUS)."""
from seguridad import validaciones
from servicios import radius


def _ruc_valido(valor):
    """RUC ecuatoriano (13 dígitos). Persona natural (3er dígito < 6): los primeros 10 deben
    ser una cédula válida. Empresa o entidad pública: se acepta por estructura
    (provincia 01-24 o 30 y no termina en 000)."""
    if len(valor) != 13 or not valor.isdigit():
        return False
    provincia = int(valor[:2])
    if not (1 <= provincia <= 24 or provincia == 30):
        return False
    if valor[-3:] == "000":
        return False
    if int(valor[2]) < 6:                       # persona natural
        return validaciones.cedula(valor[:10]) is not None
    return True


def _usuario_valido(valor):
    """Acepta una cédula válida (10 dígitos) o un RUC válido (13 dígitos)."""
    if len(valor) == 10:
        return validaciones.cedula(valor) is not None
    if len(valor) == 13:
        return _ruc_valido(valor)
    return False


def listar():
    return radius.listar_cuentas_red()


def disponible():
    return radius.activo()


def _validar_clave(clave, errores):
    if len(clave) < 8:
        errores["password"] = "La contraseña debe tener al menos 8 caracteres."
    elif len(clave) > 64:
        errores["password"] = "La contraseña es demasiado larga (máximo 64)."


def crear(formulario):
    """Devuelve (errores, datos)."""
    datos = {"username": (formulario.get("username") or "").strip(),
             "password": formulario.get("password") or ""}
    if not radius.activo():
        return {"username": "La sincronización con RADIUS está desactivada."}, datos
    errores = {}
    if not _usuario_valido(datos["username"]):
        errores["username"] = "Ingrese una cédula (10 dígitos) o un RUC (13 dígitos) válidos."
    elif radius.es_usuario_sistema(datos["username"]):
        errores["username"] = "Ese número ya pertenece a un usuario del sistema."
    elif radius.existe_usuario(datos["username"]):
        errores["username"] = "Ya existe una cuenta de red con ese número."
    _validar_clave(datos["password"], errores)
    if errores:
        return errores, datos
    radius.crear_cuenta_red(datos["username"], datos["password"])
    return {}, datos


def cambiar_clave(username, formulario):
    """Cambia solo la contraseña de una cuenta de red. Devuelve (errores, datos)."""
    datos = {"username": username, "password": formulario.get("password") or ""}
    if not radius.activo():
        return {"password": "La sincronización con RADIUS está desactivada."}, datos
    errores = {}
    if not radius.es_cuenta_red(username):
        errores["password"] = "La cuenta de red no existe."
        return errores, datos
    _validar_clave(datos["password"], errores)
    if errores:
        return errores, datos
    radius.cambiar_clave_red(username, datos["password"])
    return {}, datos


def eliminar(username):
    return None if radius.eliminar_cuenta_red(username) else "La cuenta de red no existe."
