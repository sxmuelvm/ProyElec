"""Parámetros generales del sistema. Un solo lugar para cambiarlos."""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

# Carga el .env de la raíz del proyecto (en la nube las variables vienen de Secret Manager)
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# ---- Código de tarjeta ----
LONGITUDES_TARJETA = (8, 14)          # longitudes de código de tarjeta aceptadas

# ---- Clave de acceso a sala ----
CARACTERES_CLAVE = "0123456789"      # código de 4 dígitos
LONGITUD_CLAVE = 4
VIGENCIA_CLAVE_MIN = 1                # minutos de validez del código
INTENTOS_CLAVE = 3                    # intentos por clave
SEGUNDOS_FOCO = 60                    # tiempo que la luz queda encendida

# ---- Inicio de sesión ----
INTENTOS_LOGIN = 5
BLOQUEO_LOGIN_MIN = 15
SESION_MIN = 30                       # expiración por inactividad
ESPERA_SOLICITUD_MIN = 10             # una solicitud sin atender bloquea otra durante este tiempo

# ---- Fotos de usuarios ----
FOTO_MAX_BYTES = 2 * 1024 * 1024


class Config:
    """Configuración de Flask leída del entorno."""
    SECRET_KEY = os.environ.get("SECRET_KEY", "")
    ENTORNO = os.environ.get("ENTORNO", "local")          # local | nube
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=SESION_MIN)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = ENTORNO == "nube"            # solo HTTPS en la nube
    SESSION_COOKIE_NAME = "tecnotech_sesion"
    MAX_CONTENT_LENGTH = FOTO_MAX_BYTES + 512 * 1024      # límite de cualquier petición
    JSON_AS_ASCII = False
