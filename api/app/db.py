"""Acceso a la BD con descubrimiento dinámico de roles.

Cada petición recorre los nodos configurados en DB_NODES, pregunta
pg_is_in_recovery() y elige:
  - escrituras -> el nodo que NO está en recovery (primario actual)
  - lecturas   -> cualquier nodo vivo (en orden aleatorio = reparto de carga)
Si un nodo cae o se promueve la réplica, la API se adapta sin reiniciarse.
"""
import os
import random
import psycopg
from psycopg.rows import dict_row

NODES = [n.strip() for n in os.environ["DB_NODES"].split(",")]
DB = {
    "dbname": os.environ.get("DB_NAME", "streamflix"),
    "user": os.environ.get("DB_USER", "postgres"),
    "password": os.environ["DB_PASSWORD"],
    "connect_timeout": 2,
}


class NoDatabaseAvailable(Exception):
    pass


def _connect(node: str):
    host, port = node.split(":")
    conn = psycopg.connect(host=host, port=int(port), row_factory=dict_row, **DB)
    with conn.cursor() as cur:
        cur.execute("SELECT pg_is_in_recovery() AS r")
        is_replica = cur.fetchone()["r"]
    conn.rollback()
    return conn, is_replica


def get_connection(write: bool = False):
    """Devuelve (conexion, nodo, rol)."""
    nodes = NODES[:]
    random.shuffle(nodes)
    for node in nodes:
        try:
            conn, is_replica = _connect(node)
        except psycopg.Error:
            continue
        if write and is_replica:
            conn.close()
            continue
        return conn, node, ("replica" if is_replica else "primary")
    kind = "escritura (no hay primario disponible)" if write else "lectura"
    raise NoDatabaseAvailable(f"Sin nodo disponible para {kind}")


def cluster_status():
    status = []
    for node in NODES:
        try:
            conn, is_replica = _connect(node)
            conn.close()
            status.append({"node": node, "up": True,
                           "role": "replica" if is_replica else "primary"})
        except psycopg.Error:
            status.append({"node": node, "up": False, "role": None})
    return status
