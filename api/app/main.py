import os
import socket
from typing import Optional

import psycopg
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .db import NoDatabaseAvailable, cluster_status, get_connection

INSTANCE = os.environ.get("INSTANCE_NAME", socket.gethostname())
app = FastAPI(title="StreamFlix API (HA demo)", root_path="/api")


@app.exception_handler(NoDatabaseAvailable)
def _no_db(_, exc):
    return JSONResponse(status_code=503, content={"detail": str(exc), "instance": INSTANCE})


def query(sql: str, params=(), response: Response = None):
    conn, node, role = get_connection(write=False)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    finally:
        conn.close()
    if response is not None:
        response.headers["X-Instance"] = INSTANCE
        response.headers["X-DB-Node"] = f"{node} ({role})"
    return rows


@app.get("/health")
def health(response: Response):
    """Liveness de la API + estado de cada nodo de BD."""
    response.headers["X-Instance"] = INSTANCE
    nodes = cluster_status()
    return {"status": "ok", "instance": INSTANCE, "db_nodes": nodes,
            "db_writable": any(n["up"] and n["role"] == "primary" for n in nodes)}


@app.get("/perfiles")
def perfiles(response: Response):
    return query("SELECT id, nombre, tipo FROM perfiles ORDER BY id", response=response)


@app.get("/peliculas")
def peliculas(response: Response, genero: Optional[str] = None):
    if genero:
        sql = """SELECT p.id, p.titulo, p.anio, p.calificacion, p.clasificacion
                 FROM peliculas p
                 JOIN pelicula_genero pg ON pg.pelicula_id = p.id
                 JOIN generos g ON g.id = pg.genero_id
                 WHERE g.nombre ILIKE %s ORDER BY p.titulo"""
        return query(sql, (genero,), response)
    return query("SELECT id, titulo, anio, calificacion, clasificacion FROM peliculas ORDER BY titulo",
                 response=response)


@app.get("/peliculas/{pid}")
def pelicula(pid: int, response: Response):
    rows = query("SELECT * FROM peliculas WHERE id = %s", (pid,), response)
    if not rows:
        raise HTTPException(404, "Película no encontrada")
    return rows[0]


@app.get("/series")
def series(response: Response):
    return query("SELECT id, titulo, descripcion, anio_lanzamiento, calificacion, clasificacion, estado FROM series ORDER BY titulo",
                 response=response)


@app.get("/series/{sid}/episodios")
def episodios(sid: int, response: Response):
    return query(
        """SELECT e.id AS episodio_id, t.numero_temporada, e.numero_episodio, e.titulo, e.duracion_minutos
           FROM temporadas t JOIN episodios e ON e.temporada_id = t.id
           WHERE t.serie_id = %s ORDER BY t.numero_temporada, e.numero_episodio""",
        (sid,), response)


@app.get("/perfiles/{perfil_id}/favoritos")
def favoritos(perfil_id: int, response: Response):
    return query(
        """SELECT * FROM (
             SELECT DISTINCT ON (f.pelicula_id, f.serie_id)
                    f.id, f.pelicula_id, f.serie_id,
                    COALESCE(p.titulo, s.titulo) AS titulo,
                    CASE WHEN f.pelicula_id IS NOT NULL THEN 'pelicula' ELSE 'serie' END AS tipo,
                    f.fecha_agregado
             FROM favoritos f
             LEFT JOIN peliculas p ON p.id = f.pelicula_id
             LEFT JOIN series s ON s.id = f.serie_id
             WHERE f.perfil_id = %s
             ORDER BY f.pelicula_id, f.serie_id, f.fecha_agregado DESC
           ) x ORDER BY fecha_agregado DESC""",
        (perfil_id,), response)


class FavoritoIn(BaseModel):
    perfil_id: int
    pelicula_id: Optional[int] = None
    serie_id: Optional[int] = None


class VisualizacionIn(BaseModel):
    perfil_id: int
    pelicula_id: Optional[int] = None
    episodio_id: Optional[int] = None
    porcentaje_visto: float = Field(ge=0, le=100)


def write(sql: str, params, response: Response):
    conn, node, role = get_connection(write=True)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            row = cur.fetchone()
        conn.commit()
    except psycopg.errors.IntegrityError as e:
        conn.rollback()
        raise HTTPException(400, f"Datos inválidos: {e.diag.message_primary}")
    finally:
        conn.close()
    response.headers["X-Instance"] = INSTANCE
    response.headers["X-DB-Node"] = f"{node} ({role})"
    return row


@app.post("/favoritos", status_code=201)
def agregar_favorito(body: FavoritoIn, response: Response):
    return write(
        "INSERT INTO favoritos (perfil_id, pelicula_id, serie_id) VALUES (%s,%s,%s) RETURNING id",
        (body.perfil_id, body.pelicula_id, body.serie_id), response)


@app.post("/visualizaciones", status_code=201)
def registrar_visualizacion(body: VisualizacionIn, response: Response):
    return write(
        """INSERT INTO visualizaciones (perfil_id, pelicula_id, episodio_id, porcentaje_visto)
           VALUES (%s,%s,%s,%s) RETURNING id""",
        (body.perfil_id, body.pelicula_id, body.episodio_id, body.porcentaje_visto), response)
