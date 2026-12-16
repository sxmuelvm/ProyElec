"""Activación segura del autenticador.

1. El administrador genera un código QR que lleva un ticket (nunca la llave).
2. En el teléfono, el usuario escribe su cédula y contraseña: solo así recibe su llave.
3. El usuario escribe el primer código para confirmar; recién ahí la llave se activa."""
import hashlib
import secrets

import config
from models import activacion_model, auditoria_model, usuario_model
from seguridad import cifrado, contrasenas, registro, totp, validaciones

ERROR_DATOS = "Los datos no son correctos o el código QR ya no es válido."


def _hash(ticket):
    return hashlib.sha256((ticket or "").encode()).hexdigest()


def generar_invitacion(id_usuario, base_url):
    """Crea el QR de activación. Devuelve {usuario, qr_svg, minutos} o None si el usuario no existe."""
    usuario = usuario_model.obtener(id_usuario)
    if usuario is None:
        return None
    ticket = secrets.token_urlsafe(32)
    activacion_model.crear(id_usuario, _hash(ticket), cifrado.cifrar(totp.nuevo_secreto()),
                           config.ACTIVACION_MIN)
    url = totp.url_activacion(config.URL_PUBLICA or base_url, ticket)
    return {"usuario": usuario, "qr_svg": totp.qr_svg(url), "minutos": config.ACTIVACION_MIN}


def _fallo(activacion, ip, cedula, motivo):
    """Registra el intento fallido y devuelve el mensaje para la pantalla."""
    registro.login_fallido(ip, cedula)                       # Fail2Ban lo cuenta como login fallido
    if activacion is None:
        return ERROR_DATOS
    auditoria_model.registrar("AUTENTICADOR_FALLIDO", "WEB", activacion["id_usuario"], detalle=motivo)
    restantes = activacion_model.sumar_intento(activacion["id_activacion"], config.INTENTOS_ACTIVACION)
    if restantes == 0:
        return "Se agotaron los intentos. Pida un código QR nuevo al administrador."
    return f"{ERROR_DATOS} Le quedan {restantes} intentos."


def activar(ticket, cedula, password, ip):
    """Paso 2: entrega la llave solo al dueño de la invitación. Devuelve (error, datos)."""
    cedula = validaciones.formato_cedula(cedula) or ""
    activacion = activacion_model.buscar(_hash(ticket))
    usuario = usuario_model.para_login(cedula) if validaciones.cedula(cedula) else None
    # Siempre se verifica un hash (aunque no exista el usuario) para que la respuesta tarde lo mismo
    clave_ok = contrasenas.verificar(password or "", usuario["password"] if usuario else contrasenas.HASH_FALSO)

    if activacion is None or not activacion["vigente"] or activacion["entregada_en"] is not None:
        registro.login_fallido(ip, cedula)
        return "Este código QR venció o ya se usó. Pida uno nuevo al administrador.", None
    if not (usuario and clave_ok and usuario["id_usuario"] == activacion["id_usuario"]):
        return _fallo(activacion, ip, cedula, "cédula o contraseña incorrecta"), None
    if not activacion_model.marcar_entregada(activacion["id_activacion"], config.ACTIVACION_MIN):
        return ERROR_DATOS, None

    return None, {
        "secreto": cifrado.descifrar(activacion["secreto"]),
        "cedula": usuario["cedula"],
        "nombre": f'{usuario["nombre_usuario"]} {usuario["apellido_usuario"]}',
    }


def confirmar(ticket, codigo, ip):
    """Paso 3: el usuario prueba el primer código. Devuelve None si quedó activado o el error."""
    activacion = activacion_model.buscar(_hash(ticket))
    if (activacion is None or not activacion["vigente"] or activacion["entregada_en"] is None
            or activacion["confirmada_en"] is not None):
        return "Este código QR venció o ya se usó. Pida uno nuevo al administrador."
    codigo = validaciones.clave(codigo)
    if not codigo or totp.verificar(activacion["secreto"], codigo, None)[0] != "OK":
        return _fallo(activacion, ip, "", "código de confirmación incorrecto").replace(
            ERROR_DATOS, "Código incorrecto. Revise que la hora del teléfono sea la correcta.")
    if not activacion_model.confirmar(activacion["id_activacion"], activacion["id_usuario"],
                                      activacion["secreto"]):
        return "Este código QR ya se usó."
    return None


def quitar(id_usuario):
    """Desactiva el autenticador del usuario y anula sus códigos QR pendientes."""
    if usuario_model.obtener(id_usuario) is None:
        return "El usuario no existe."
    activacion_model.anular_pendientes(id_usuario)
    usuario_model.guardar_totp(id_usuario, None)
    return None
