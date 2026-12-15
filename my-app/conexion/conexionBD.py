"""Conexión a MySQL con usertech. Local por host, en la nube por socket de Cloud SQL."""
import logging
import os
from contextlib import contextmanager

import mysql.connector
from mysql.connector import pooling

log = logging.getLogger(__name__)
_pool = None


def _crear_pool():
    datos = dict(
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASS"],
        database=os.environ["DB_NAME"],
        charset="utf8mb4",
        collation="utf8mb4_general_ci",
        time_zone=os.environ.get("DB_ZONA_HORARIA", "-05:00"),   # hora de Ecuador
        autocommit=False,
    )
    socket = os.environ.get("INSTANCE_UNIX_SOCKET")
    if socket:
        datos["unix_socket"] = socket
    else:
        datos["host"] = os.environ.get("DB_HOST", "localhost")
        datos["port"] = int(os.environ.get("DB_PORT", "3306"))
    return pooling.MySQLConnectionPool(pool_name="tecnotech", pool_size=5, **datos)


@contextmanager
def cursor():
    """Entrega un cursor de diccionarios; confirma al terminar o revierte si hay error."""
    global _pool
    if _pool is None:
        _pool = _crear_pool()
    con = _pool.get_connection()
    cur = con.cursor(dictionary=True)
    try:
        yield cur
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        cur.close()
        con.close()


def consultar(sql, parametros=(), uno=False):
    """SELECT parametrizado. uno=True devuelve una fila o None."""
    with cursor() as cur:
        cur.execute(sql, parametros)
        return cur.fetchone() if uno else cur.fetchall()


def ejecutar(sql, parametros=()):
    """INSERT/UPDATE/DELETE parametrizado. Devuelve (filas_afectadas, ultimo_id)."""
    with cursor() as cur:
        cur.execute(sql, parametros)
        return cur.rowcount, cur.lastrowid
