"""Seguridad: cifrado de las semillas del autenticador en la base de datos.

Si el .env define CLAVE_CIFRADO (clave Fernet), las semillas TOTP se guardan cifradas;
así un volcado de la base no permite generar códigos. Sin CLAVE_CIFRADO se guardan tal cual.
Generar la clave:  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
"""
import config

_PREFIJO = "f1:"
_fernet = None


def _motor():
    global _fernet
    if _fernet is None and config.CLAVE_CIFRADO:
        from cryptography.fernet import Fernet
        _fernet = Fernet(config.CLAVE_CIFRADO.encode())
    return _fernet


def cifrar(texto):
    motor = _motor()
    if motor is None:
        return texto
    return _PREFIJO + motor.encrypt(texto.encode()).decode()


def descifrar(guardado):
    if not guardado or not guardado.startswith(_PREFIJO):
        return guardado
    motor = _motor()
    if motor is None:
        raise RuntimeError("La semilla está cifrada pero falta CLAVE_CIFRADO en el .env.")
    return motor.decrypt(guardado[len(_PREFIJO):].encode()).decode()
