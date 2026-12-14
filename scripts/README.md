# Scripts

Datos de demostración, carga inicial y utilidades operativas.

| Script | Qué hace |
|---|---|
| `seed.py` | Borra y vuelve a crear recintos, organizadores, eventos y el usuario administrador en MongoDB (`admin@ticketflow.com` / `Admin123!`). Crea los índices con la misma definición que usa la API. |
| `sync_postgres.py` | Copia los datos de MongoDB al modelo relacional de PostgreSQL para la comparación de rendimiento. Se puede repetir: vacía las tablas y las vuelve a llenar. |
| `postgres/schema.sql` | Esquema relacional equivalente. Docker lo aplica al crear el volumen de PostgreSQL y `sync_postgres.py` lo vuelve a aplicar en cada ejecución. |

## Uso con Docker Compose

```bash
docker compose up -d --build
docker compose exec api python scripts/seed.py
docker compose exec api python scripts/sync_postgres.py
docker compose exec postgres psql -U ticketflow -d ticketflow_compare -c "\dt"
```

`sync_postgres.py` no carga las filas cuyas referencias ya no existen en MongoDB
(por ejemplo, órdenes de usuarios borrados al repetir el seed) y las informa al final.
