"""Seguridad: hash de contraseñas con bcrypt.

Las contraseñas antiguas (scrypt de werkzeug) se siguen aceptando y se convierten a bcrypt
automáticamente la próxima vez que el usuario inicia sesión.
"""
import bcrypt
from werkzeug.security import check_password_hash

import config

_LIMITE_BYTES = 72          # bcrypt solo usa los primeros 72 bytes: se rechaza lo que exceda


def generar(password):
    datos = password.encode("utf-8")
    if len(datos) > _LIMITE_BYTES:
        raise ValueError("La contraseña excede 72 bytes.")
    return bcrypt.hashpw(datos, bcrypt.gensalt(config.COSTO_BCRYPT)).decode("ascii")


def verificar(password, hash_guardado):
    """True si la contraseña coincide con el hash (bcrypt o scrypt heredado)."""
    if not password or not hash_guardado:
        return False
    datos = password.encode("utf-8")
    if hash_guardado.startswith(("$2a$", "$2b$", "$2y$")):
        if len(datos) > _LIMITE_BYTES:
            return False
        try:
            return bcrypt.checkpw(datos, hash_guardado.encode("ascii"))
        except ValueError:
            return False
    if hash_guardado.startswith(("scrypt:", "pbkdf2:")):
        return check_password_hash(hash_guardado, password)
    return False


def requiere_migracion(hash_guardado):
    """True si el hash no es bcrypt o usa un costo menor al configurado."""
    if not hash_guardado.startswith(("$2a$", "$2b$", "$2y$")):
        return True
    try:
        return int(hash_guardado.split("$")[2]) < config.COSTO_BCRYPT
    except (IndexError, ValueError):
        return True


# Hash de relleno: si la cédula no existe se verifica contra él para que la respuesta
# tarde lo mismo y no revele qué cédulas están registradas.
HASH_FALSO = bcrypt.hashpw(b"relleno-sin-uso", bcrypt.gensalt(config.COSTO_BCRYPT)).decode("ascii")
