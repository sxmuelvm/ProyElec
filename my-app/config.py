"""Parámetros generales del sistema. Un solo lugar para cambiarlos."""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent

# Lee el .env de la raíz del proyecto
load_dotenv(RAIZ_PROYECTO / ".env")


def _bool(nombre, defecto="0"):
    return os.environ.get(nombre, defecto).strip().lower() in ("1", "true", "si", "sí", "yes")


# ---- Tarjeta RFID (8 o 14 caracteres) ----
LONGITUDES_TARJETA = (8, 14)

# ---- Clave generada por el administrador (modo 2FA_ADMIN) ----
CARACTERES_CLAVE = "0123456789"      # código de 4 dígitos
LONGITUD_CLAVE = 4
VIGENCIA_CLAVE_MIN = 2                # minutos de validez del código
INTENTOS_CLAVE = 3                    # intentos por clave
SEGUNDOS_FOCO = 60                    # tiempo que la luz queda encendida en la pantalla web

# ---- Autenticador propio (modo 2FA_TOTP) ----
TOTP_DIGITOS = 4                      # mismo largo que la clave: se escribe en el teclado 4x3
TOTP_INTERVALO = 120                  # segundos que dura cada código
TOTP_EMISOR = "TecnoTech"
INTENTOS_TOTP = 3                     # códigos erróneos antes de bloquear la tarjeta
BLOQUEO_TOTP_MIN = 5                  # minutos de bloqueo tras agotar los intentos
ACTIVACION_MIN = 10                   # minutos que vale el código QR para activar el autenticador
INTENTOS_ACTIVACION = 5               # fallos antes de anular ese código QR

# ---- Lector físico (Arduino) ----
VENTANA_CODIGO_SEG = 30               # tiempo para escribir el código tras pasar la tarjeta
LECTOR_CREAR_SEG = 30                 # tiempo que el lector espera una tarjeta en modo CREAR
MODOS_AUTH = {"1FA": "Solo tarjeta (1FA)",
              "2FA_TOTP": "Tarjeta + autenticador (2FA TOTP)",
              "2FA_ADMIN": "Tarjeta + clave del administrador (2FA)"}

# ---- Inicio de sesión ----
INTENTOS_LOGIN = 5
BLOQUEO_LOGIN_MIN = 15
SESION_MIN = 30                       # expiración por inactividad
ESPERA_SOLICITUD_MIN = 10             # una solicitud sin atender bloquea otra durante este tiempo
COSTO_BCRYPT = 12                     # 2^12 rondas

# ---- Fotos de salas ----
FOTO_MAX_BYTES = 2 * 1024 * 1024

# ---- Variables de entorno (.env) ----
ENTORNO = os.environ.get("ENTORNO", "local")                       # local | nube
DETRAS_DE_PROXY = _bool("DETRAS_DE_PROXY") or ENTORNO == "nube"    # nginx o Cloud Run delante
SERIAL_PUERTO = os.environ.get("SERIAL_PUERTO", "").strip()        # COM3 | /dev/ttyUSB0 | socket://IP:PUERTO
SERIAL_BAUDIOS = int(os.environ.get("SERIAL_BAUDIOS", "115200"))
LOG_DIR = Path(os.environ.get("LOG_DIR", str(RAIZ_PROYECTO / "logs")))
LOG_ACCESOS = _bool("LOG_ACCESOS")                                 # access.log propio (sin nginx)
RADIUS_SINCRONIZAR = _bool("RADIUS_SINCRONIZAR")
RADIUS_DB = os.environ.get("RADIUS_DB", "radius")
URL_PUBLICA = os.environ.get("URL_PUBLICA", "").rstrip("/")        # para el QR del autenticador
CLAVE_CIFRADO = os.environ.get("CLAVE_CIFRADO", "").strip()        # cifra las semillas TOTP


class Config:
    """Configuración de Flask leída del entorno."""
    SECRET_KEY = os.environ.get("SECRET_KEY", "")
    ENTORNO = ENTORNO
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=SESION_MIN)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = ENTORNO == "nube" or _bool("COOKIE_SEGURA")   # solo HTTPS
    SESSION_COOKIE_NAME = "tecnotech_sesion"
    MAX_CONTENT_LENGTH = FOTO_MAX_BYTES + 512 * 1024      # límite de cualquier petición
    JSON_AS_ASCII = False
