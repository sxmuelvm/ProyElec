"""Seguridad: validación de cédula, tarjeta, clave, contraseña, búsqueda, fechas y fotos de salas.
El navegador solo ayuda; estas funciones deciden."""
import re
from datetime import date

import config

_RE_CEDULA = re.compile(r"^\d{10}$")
_RE_HEX = re.compile(r"^[0-9A-F]+$")
_RE_CORREO = re.compile(r"^[^\s@]{1,64}@[^\s@]{1,190}\.[A-Za-z]{2,}$")
_RE_NOMBRE = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ' ]+$")
_RE_SIMBOLO = re.compile(r"[^A-Za-z0-9\s]")


def limpiar(valor, maximo=200):
    """Texto sin espacios sobrantes y con un máximo de caracteres."""
    return " ".join((valor or "").split())[:maximo]


def cedula(valor):
    """Cédula ecuatoriana válida: 10 dígitos, provincia 01-24 o 30, tercer dígito menor
    que 6 y dígito verificador correcto (algoritmo módulo 10)."""
    valor = (valor or "").strip()
    if not _RE_CEDULA.match(valor):
        return None
    provincia = int(valor[:2])
    if not (1 <= provincia <= 24 or provincia == 30) or int(valor[2]) >= 6:
        return None
    suma = 0
    for digito, coeficiente in zip(valor[:9], (2, 1, 2, 1, 2, 1, 2, 1, 2)):
        producto = int(digito) * coeficiente
        suma += producto - 9 if producto > 9 else producto
    return valor if (10 - suma % 10) % 10 == int(valor[9]) else None


def formato_cedula(valor):
    """Solo comprueba los 10 dígitos (para el inicio de sesión, sin revelar si es válida)."""
    valor = (valor or "").strip()
    return valor if _RE_CEDULA.match(valor) else None


def tarjeta(valor):
    """UID hexadecimal en mayúsculas con una de las longitudes permitidas."""
    valor = (valor or "").strip().upper().replace(" ", "").replace(":", "")
    if len(valor) in config.LONGITUDES_TARJETA and _RE_HEX.match(valor):
        return valor
    return None


def clave(valor):
    """Código de 4 dígitos (clave del administrador o código del autenticador)."""
    valor = (valor or "").strip().upper()
    if len(valor) == config.LONGITUD_CLAVE and all(c in config.CARACTERES_CLAVE for c in valor):
        return valor
    return None


def nombre(valor):
    valor = limpiar(valor, 50)
    return valor if len(valor) >= 2 and _RE_NOMBRE.match(valor) else None


def correo(valor):
    valor = (valor or "").strip().lower()
    return valor if len(valor) <= 100 and _RE_CORREO.match(valor) else None


def error_password(valor, cedula_usuario=""):
    """Devuelve el motivo por el que la contraseña no cumple la política, o None si cumple."""
    if not 8 <= len(valor) <= 64:
        return "La contraseña debe tener entre 8 y 64 caracteres."
    if len(valor.encode("utf-8")) > 72:
        return "La contraseña es demasiado larga (use menos tildes o símbolos especiales)."
    if any(c.isspace() for c in valor):
        return "La contraseña no puede tener espacios."
    if not re.search(r"[A-Z]", valor):
        return "La contraseña necesita al menos una mayúscula."
    if not re.search(r"[a-z]", valor):
        return "La contraseña necesita al menos una minúscula."
    if not re.search(r"\d", valor):
        return "La contraseña necesita al menos un número."
    if not _RE_SIMBOLO.search(valor):
        return "La contraseña necesita al menos un símbolo."
    if cedula_usuario and valor == cedula_usuario:
        return "La contraseña no puede ser igual a la cédula."
    return None


def busqueda(valor):
    """Detecta el modo: ('cedula', '0102...') | ('nombre', [palabras]) | (None, mensaje)."""
    valor = limpiar(valor, 60)
    if not valor:
        return None, ""
    if valor.isdigit():
        if len(valor) > 10:
            return None, "La cédula tiene 10 dígitos."
        if len(valor) < 10:
            return None, "Escriba los 10 dígitos de la cédula."
        return "cedula", valor
    if not _RE_NOMBRE.match(valor):
        return None, "Busque por cédula (solo números) o por nombre (solo letras)."
    if len(valor.replace(" ", "")) < 3:
        return None, "Escriba al menos 3 letras del nombre."
    return "nombre", valor.split()


def fecha(valor):
    try:
        return date.fromisoformat((valor or "").strip())
    except ValueError:
        return None


def leer_imagen(archivo):
    """Lee una foto subida. Devuelve (contenido, extension, error); todo None si no se subió."""
    if archivo is None or not archivo.filename:
        return None, None, None
    contenido = archivo.read(config.FOTO_MAX_BYTES + 1)
    if len(contenido) > config.FOTO_MAX_BYTES:
        return None, None, "La foto no puede pesar más de 2 MB."
    extension = tipo_imagen(contenido)
    if extension is None:
        return None, None, "La foto debe ser PNG o JPG."
    return contenido, extension, None


def tipo_imagen(contenido):
    """Reconoce PNG o JPEG por su firma binaria (no por la extensión del archivo)."""
    if contenido.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if contenido.startswith(b"\xff\xd8\xff"):
        return "jpg"
    return None
