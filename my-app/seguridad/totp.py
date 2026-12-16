"""Autenticador propio (TOTP, RFC 6238): códigos de 4 dígitos que cambian cada 120 s.
Hecho a mano porque pyotp no acepta menos de 6 dígitos."""
import base64
import hashlib
import hmac
import io
import secrets
import struct
import time
from urllib.parse import quote

import qrcode
import qrcode.image.svg

import config
from seguridad import cifrado


def nuevo_secreto():
    """Semilla aleatoria de 160 bits en Base32 (32 caracteres A-Z y 2-7)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def _bytes_secreto(secreto):
    limpio = secreto.upper().replace(" ", "")
    return base64.b32decode(limpio + "=" * (-len(limpio) % 8))


def paso_actual(ahora=None):
    return int((ahora or time.time()) // config.TOTP_INTERVALO)


def codigo(secreto, paso=None):
    """Código del intervalo indicado (por defecto, el actual). RFC 6238 / RFC 4226."""
    paso = paso_actual() if paso is None else paso
    resumen = hmac.new(_bytes_secreto(secreto), struct.pack(">Q", paso), hashlib.sha1).digest()
    desplazamiento = resumen[-1] & 0x0F
    binario = struct.unpack(">I", resumen[desplazamiento:desplazamiento + 4])[0] & 0x7FFFFFFF
    return str(binario % 10 ** config.TOTP_DIGITOS).zfill(config.TOTP_DIGITOS)


def verificar(secreto_guardado, codigo_ingresado, ultimo_paso):
    """Devuelve ("OK", paso), ("REUSADO", paso) o ("INCORRECTO", None)."""
    if not secreto_guardado:
        return "INCORRECTO", None
    secreto = cifrado.descifrar(secreto_guardado)
    actual = paso_actual()
    for paso in (actual, actual - 1):                       # tolerancia de un intervalo
        if hmac.compare_digest(codigo(secreto, paso), codigo_ingresado):
            if ultimo_paso is not None and paso <= ultimo_paso:
                return "REUSADO", paso
            return "OK", paso
    return "INCORRECTO", None


def segundos_restantes():
    return config.TOTP_INTERVALO - int(time.time()) % config.TOTP_INTERVALO


def url_activacion(base_url, ticket):
    """Enlace del código QR. Lleva solo el ticket de activación (nunca la llave), en el
    fragmento (#...), que el navegador no envía en la petición ni guarda en los logs."""
    return f"{base_url.rstrip('/')}/autenticador#t={quote(ticket)}"


def qr_svg(texto):
    """Código QR como SVG en línea (sin archivos ni librerías de imágenes)."""
    imagen = qrcode.make(texto, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    salida = io.BytesIO()
    imagen.save(salida)
    svg = salida.getvalue().decode("utf-8")
    inicio = svg.find("<svg")
    return svg[inicio:] if inicio >= 0 else svg
