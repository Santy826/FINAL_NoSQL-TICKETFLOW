"""Copia los datos de MongoDB al modelo relacional de PostgreSQL.

Sirve para comparar ambos motores con el mismo conjunto de datos.

Uso (con Docker Compose):
    docker compose exec api python scripts/seed.py            # datos de ejemplo en MongoDB
    docker compose exec api python scripts/sync_postgres.py   # misma información en PostgreSQL

Cada ejecución aplica scripts/postgres/schema.sql (idempotente), vacía las
tablas y las vuelve a llenar. Las filas cuyas referencias ya no existen en
MongoDB (por ejemplo, una orden de un usuario borrado al repetir el seed) no
se cargan, para respetar las llaves foráneas, y se informan al final.
"""
from __future__ import annotations

import json
import os
import socket
from pathlib import Path

import psycopg
from pymongo import MongoClient

SCHEMA_PATH = Path(__file__).resolve().parent / "postgres" / "schema.sql"

TABLES = [
    "validaciones", "devoluciones", "boletas", "orden_items", "ordenes",
    "reserva_items", "reservas", "precios_funcion", "funciones", "eventos",
    "ubicaciones", "secciones", "recintos", "usuarios", "organizadores",
]


def _resolve(env_name: str, docker_url: str, local_url: str, host: str) -> str:
    value = os.getenv(env_name)
    if value:
        return value
    try:
        socket.gethostbyname(host)
        return docker_url
    except socket.gaierror:
        return local_url


MONGO_URI = _resolve("MONGO_URI", "mongodb://mongodb:27017", "mongodb://localhost:27017", "mongodb")
MONGO_DB = os.getenv("MONGO_DATABASE", "ticketflow")
POSTGRES_URI = _resolve(
    "POSTGRES_URI",
    "postgresql://ticketflow:ticketflow@postgres:5432/ticketflow_compare",
    "postgresql://ticketflow:ticketflow@localhost:5432/ticketflow_compare",
    "postgres",
)


def _locations(section: dict) -> list[tuple]:
    """Sillas y mesas con el mismo identificador que usa la API (reservation_service._seat_ids)."""
    code = section["codigo"]
    if section.get("tipo") == "numerada":
        return [
            (f"{code}-{row['fila']}-{number}", str(row["fila"]), number, None, 1)
            for row in section.get("filas", [])
            for number in range(1, int(row.get("sillas", 0)) + 1)
        ]
    if section.get("tipo") == "mesa":
        return [
            (f"{code}-{table['mesa']}", None, None, str(table["mesa"]), int(table.get("capacidad", 1)))
            for table in section.get("mesas", [])
        ]
    return []


def _capacity(section: dict, locations: list[tuple]) -> int:
    if section.get("tipo") in ("numerada", "mesa") and locations:
        return sum(location[4] for location in locations)
    return int(section.get("capacidad", 0))


class Loader:
    def __init__(self, cursor):
        self.cursor = cursor
        self.loaded: dict[str, set] = {}
        self.counts: dict[str, int] = {}
        self.skipped: dict[str, int] = {}

    def insert(self, table: str, columns: list[str], rows: list[tuple], key_index: int | None = 0) -> None:
        if rows:
            placeholders = ", ".join(["%s"] * len(columns))
            self.cursor.executemany(
                f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})",
                rows,
            )
        self.counts[table] = self.counts.get(table, 0) + len(rows)
        if key_index is not None:
            self.loaded.setdefault(table, set()).update(row[key_index] for row in rows)

    def keep(self, table: str, rows: list[tuple], checks: list[tuple[int, str, bool]]) -> list[tuple]:
        """Descarta filas cuyas llaves foráneas apuntan a filas no cargadas.

        checks: (posición de la columna, tabla referida, ¿admite nulo?).
        """
        kept = []
        for row in rows:
            valid = all(
                (row[position] is None and nullable) or row[position] in self.loaded.get(target, set())
                for position, target, nullable in checks
            )
            if valid:
                kept.append(row)
        if len(kept) != len(rows):
            self.skipped[table] = self.skipped.get(table, 0) + len(rows) - len(kept)
        return kept


def sync() -> dict:
    mongo = MongoClient(MONGO_URI)
    db = mongo[MONGO_DB]
    print(f"MongoDB:    {MONGO_URI}/{MONGO_DB}")
    print(f"PostgreSQL: {POSTGRES_URI.rsplit('@', 1)[-1]}")

    with psycopg.connect(POSTGRES_URI) as conn, conn.cursor() as cur:
        cur.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
        cur.execute(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE")
        load = Loader(cur)

        organizers = list(db.organizadores.find())
        load.insert("organizadores", ["id", "razon_social", "nit", "contacto", "telefono", "comision", "politica_devolucion"], [
            (o["_id"], o.get("razonSocial") or o["_id"], o.get("nit"), o.get("contacto"), o.get("telefono"),
             o.get("comision", 0), o.get("politicaDevolucion"))
            for o in organizers
        ])

        users = [
            (u["_id"], u.get("nombre"), u.get("correo"), u.get("contrasenaHash"), u.get("fechaNacimiento") or None,
             u.get("rol"), u.get("organizadorId"))
            for u in db.usuarios.find()
        ]
        load.insert("usuarios", ["id", "nombre", "correo", "contrasena_hash", "fecha_nacimiento", "rol", "organizador_id"],
                    load.keep("usuarios", users, [(6, "organizadores", True)]))

        venues = list(db.recintos.find())
        load.insert("recintos", ["id", "nombre", "tipo", "ciudad", "direccion"], [
            (v["_id"], v.get("nombre") or v["_id"], v.get("tipo"), v.get("ciudad"), v.get("direccion")) for v in venues
        ])
        sections, locations = [], []
        for venue in venues:
            for section in venue.get("secciones", []):
                section_locations = _locations(section)
                sections.append((venue["_id"], section["codigo"], section.get("tipo"), _capacity(section, section_locations)))
                locations.extend((venue["_id"], section["codigo"], *location) for location in section_locations)
        load.insert("secciones", ["recinto_id", "codigo", "tipo", "capacidad"], sections, key_index=None)
        load.insert("ubicaciones", ["recinto_id", "seccion_codigo", "ubicacion_id", "fila", "numero", "mesa", "capacidad"],
                    locations, key_index=None)

        events = list(db.eventos.find())
        load.insert("eventos", ["id", "organizador_id", "nombre", "categoria", "estado", "restriccion_edad", "atributos"],
                    load.keep("eventos", [
                        (e["_id"], e.get("organizadorId"), e.get("nombre") or e["_id"], e.get("categoria"), e.get("estado", "borrador"),
                         e.get("restriccionEdad"), json.dumps(e.get("atributos") or {}, default=str))
                        for e in events
                    ], [(1, "organizadores", False)]))
        shows, prices = [], []
        for event in events:
            for show in event.get("funciones", []):
                shows.append((show["funcionId"], event["_id"], show.get("recintoId"), show.get("ciudad"),
                              show.get("fechaHora"), show.get("estado")))
                prices.extend((show["funcionId"], code, price) for code, price in (show.get("precios") or {}).items())
        load.insert("funciones", ["id", "evento_id", "recinto_id", "ciudad", "fecha_hora", "estado"],
                    load.keep("funciones", shows, [(1, "eventos", False), (2, "recintos", False)]))
        load.insert("precios_funcion", ["funcion_id", "seccion_codigo", "precio"],
                    load.keep("precios_funcion", prices, [(0, "funciones", False)]), key_index=None)

        reservations = list(db.reservas.find())
        load.insert("reservas", ["id", "funcion_id", "usuario_id", "estado", "creada_en", "expira_en"],
                    load.keep("reservas", [
                        (r["_id"], r.get("funcionId"), r.get("usuarioId"), r.get("estado"), r.get("creadaEn"), r.get("expiraEn"))
                        for r in reservations
                    ], [(1, "funciones", False), (2, "usuarios", False)]))
        load.insert("reserva_items", ["reserva_id", "seccion_codigo", "silla", "cantidad"],
                    load.keep("reserva_items", [
                        (r["_id"], item.get("seccion"), item.get("silla") or None, int(item.get("cantidad") or 1))
                        for r in reservations for item in r.get("items", [])
                    ], [(0, "reservas", False)]), key_index=None)

        orders = list(db.ordenes.find())
        load.insert("ordenes", ["id", "reserva_id", "comprador_id", "funcion_id", "organizador_id", "categoria",
                                "edad_comprador", "subtotal", "estado", "metodo_pago", "idempotency_key", "fecha_creacion"],
                    load.keep("ordenes", [
                        (o["_id"], o.get("reservaId"), o.get("compradorId"), o.get("funcionId"), o.get("organizadorId"),
                         o.get("categoria"), o.get("edadComprador"), o.get("subtotal", 0), o.get("estado"),
                         o.get("metodoPago"), o.get("idempotencyKey"), o.get("fechaCreacion"))
                        for o in orders
                    ], [(1, "reservas", True), (2, "usuarios", False), (3, "funciones", False), (4, "organizadores", True)]))
        load.insert("orden_items", ["orden_id", "seccion_codigo", "silla", "cantidad", "precio_unitario", "subtotal"],
                    load.keep("orden_items", [
                        (o["_id"], item.get("seccion"), item.get("silla") or None, int(item.get("cantidad") or 1),
                         item.get("precioUnitario", 0), item.get("subtotal", 0))
                        for o in orders for item in o.get("items", [])
                    ], [(0, "ordenes", False)]), key_index=None)

        load.insert("boletas", ["id", "codigo", "orden_id", "comprador_id", "funcion_id", "seccion_codigo", "silla",
                                "cantidad", "precio", "estado", "emitida_en", "usada_en"],
                    load.keep("boletas", [
                        (b["_id"], b.get("codigo"), b.get("ordenId"), b.get("compradorId"), b.get("funcionId"), b.get("seccion"),
                         b.get("silla") or None, int(b.get("cantidad") or 1), b.get("precio", 0), b.get("estado"),
                         b.get("emitidaEn"), b.get("usadaEn"))
                        for b in db.boletas.find()
                    ], [(2, "ordenes", False), (3, "usuarios", False), (4, "funciones", False)]))

        load.insert("devoluciones", ["id", "orden_id", "boleta_id", "comprador_id", "tipo", "motivo", "nueva_funcion_id",
                                     "monto", "estado", "solicitada_en", "procesada_en"],
                    load.keep("devoluciones", [
                        (d["_id"], d.get("ordenId"), d.get("boletaId"), d.get("compradorId"), d.get("tipo"), d.get("motivo"),
                         d.get("nuevaFuncionId"), d.get("monto", 0), d.get("estado"), d.get("solicitadaEn"), d.get("procesadaEn"))
                        for d in db.devoluciones.find()
                    ], [(1, "ordenes", False), (2, "boletas", False), (3, "usuarios", False), (6, "funciones", True)]))

        load.insert("validaciones", ["id", "boleta_id", "codigo_presentado", "resultado", "puerta", "validador_id", "fecha"], [
            (v["_id"], v.get("boletaId"), v.get("codigoPresentado"), v.get("resultado"), v.get("puerta"),
             v.get("validadorId"), v.get("fecha"))
            for v in db.validaciones.find()
        ])

        conn.commit()

    mongo.close()
    print("\nFilas cargadas en PostgreSQL:")
    for table in reversed(TABLES):
        omitted = load.skipped.get(table)
        print(f"  {table:16} {load.counts.get(table, 0):>7}" + (f"   ({omitted} omitidas: referencias inexistentes)" if omitted else ""))
    print("Sincronización completada.")
    return {"counts": load.counts, "skipped": load.skipped}


if __name__ == "__main__":
    sync()
