"""Conexión a MariaDB/MySQL con SQLAlchemy (usuario usertech).

Local o servidor Linux: por host y puerto. Cloud Run: por el socket de Cloud SQL.
Cada hilo usa su propia sesión (scoped_session); Flask la cierra al terminar la petición
y el hilo del Arduino abre y cierra la suya con `sesion()`.
"""
import logging
import os
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import scoped_session, sessionmaker

log = logging.getLogger(__name__)
_motor = None
_fabrica = scoped_session(sessionmaker(autoflush=True, expire_on_commit=False))


def _crear_motor():
    url = URL.create(
        "mysql+pymysql",
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASS"],                    # URL.create escapa caracteres especiales
        host=None if os.environ.get("INSTANCE_UNIX_SOCKET") else os.environ.get("DB_HOST", "localhost"),
        port=None if os.environ.get("INSTANCE_UNIX_SOCKET") else int(os.environ.get("DB_PORT", "3306")),
        database=os.environ["DB_NAME"],
        query={"charset": "utf8mb4"},
    )
    argumentos = {
        "init_command": "SET time_zone = '%s'" % _zona_horaria(),   # hora de Ecuador en NOW()/CURDATE()
    }
    socket = os.environ.get("INSTANCE_UNIX_SOCKET")
    if socket:
        argumentos["unix_socket"] = socket
    return create_engine(
        url,
        connect_args=argumentos,
        pool_size=5,
        max_overflow=5,
        pool_pre_ping=True,          # detecta conexiones caídas (p. ej. tras reiniciar MariaDB)
        pool_recycle=1800,
        echo=False,
        hide_parameters=True,        # los valores de las consultas nunca aparecen en los logs
    )


def _zona_horaria():
    zona = os.environ.get("DB_ZONA_HORARIA", "-05:00").strip()
    # Solo se acepta el formato ±HH:MM para que no pueda inyectarse SQL desde el .env
    if len(zona) == 6 and zona[0] in "+-" and zona[1:3].isdigit() and zona[3] == ":" and zona[4:].isdigit():
        return zona
    raise RuntimeError("DB_ZONA_HORARIA debe tener el formato ±HH:MM, por ejemplo -05:00.")


def motor():
    global _motor
    if _motor is None:
        _motor = _crear_motor()
        _fabrica.configure(bind=_motor)
    return _motor


def Sesion():
    """Sesión de SQLAlchemy del hilo actual."""
    motor()
    return _fabrica()


def cerrar_sesion_hilo(_error=None):
    """Devuelve la conexión al pool. Flask la llama al terminar cada petición."""
    _fabrica.remove()


@contextmanager
def sesion():
    """Bloque transaccional: confirma al terminar o revierte si hay error.

    Se puede anidar: solo el bloque más externo confirma. Así una operación compuesta
    (por ejemplo, crear un usuario y sus credenciales Wi-Fi) se guarda completa o nada.
    """
    s = Sesion()
    profundidad = s.info.get("profundidad", 0)
    s.info["profundidad"] = profundidad + 1
    try:
        yield s
        if profundidad == 0:
            s.commit()
        else:
            s.flush()
    except Exception:
        if profundidad == 0:
            s.rollback()
        raise
    finally:
        s.info["profundidad"] = profundidad


def filas(resultado):
    """Convierte un resultado de SQLAlchemy en una lista de diccionarios."""
    return [dict(fila) for fila in resultado.mappings()]


def fila(resultado):
    """Primera fila como diccionario, o None."""
    primera = resultado.mappings().first()
    return dict(primera) if primera is not None else None
