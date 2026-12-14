-- =====================================================================
-- TicketFlow: modelo relacional equivalente para la comparación con MongoDB
-- ---------------------------------------------------------------------
-- Docker lo ejecuta al crear el contenedor (docker-entrypoint-initdb.d) y
-- scripts/sync_postgres.py lo vuelve a aplicar antes de cargar datos.
-- Todo usa IF NOT EXISTS, así que se puede ejecutar varias veces.
--
-- Diferencias con el modelo documental:
--   * Lo que en MongoDB va embebido aquí son tablas hijas:
--       recintos.secciones[]          -> secciones
--       secciones[].filas / .mesas    -> ubicaciones (silla o mesa vendible)
--       eventos.funciones[]           -> funciones
--       funciones[].precios{}         -> precios_funcion
--       reservas/ordenes .items[]     -> reserva_items / orden_items
--   * eventos.atributos es libre por categoría: se guarda como JSONB.
--   * Los identificadores son los mismos de MongoDB (texto), para comparar
--     consultas sobre el mismo conjunto de datos.
-- =====================================================================

CREATE TABLE IF NOT EXISTS organizadores (
    id                  TEXT PRIMARY KEY,
    razon_social        TEXT NOT NULL,
    nit                 TEXT,
    contacto            TEXT,
    telefono            TEXT,
    comision            NUMERIC(5, 2) NOT NULL DEFAULT 0,
    politica_devolucion TEXT
);

CREATE TABLE IF NOT EXISTS usuarios (
    id               TEXT PRIMARY KEY,
    nombre           TEXT,
    correo           TEXT NOT NULL UNIQUE,
    contrasena_hash  TEXT,
    fecha_nacimiento DATE,
    rol              TEXT NOT NULL
                     CHECK (rol IN ('comprador', 'organizador', 'administrador', 'validador')),
    organizador_id   TEXT REFERENCES organizadores (id)
);

CREATE TABLE IF NOT EXISTS recintos (
    id        TEXT PRIMARY KEY,
    nombre    TEXT NOT NULL,
    tipo      TEXT,
    ciudad    TEXT,
    direccion TEXT
);

CREATE TABLE IF NOT EXISTS secciones (
    recinto_id TEXT NOT NULL REFERENCES recintos (id) ON DELETE CASCADE,
    codigo     TEXT NOT NULL,
    tipo       TEXT NOT NULL CHECK (tipo IN ('numerada', 'general', 'mesa')),
    -- numerada: número de sillas; mesa: suma de capacidades; general: aforo.
    capacidad  INTEGER NOT NULL DEFAULT 0 CHECK (capacidad >= 0),
    PRIMARY KEY (recinto_id, codigo)
);

-- Unidad vendible con ubicación fija: una silla numerada o una mesa.
-- ubicacion_id usa el mismo formato que la API: NORTE-1-5, PRINCIPAL-M1.
CREATE TABLE IF NOT EXISTS ubicaciones (
    recinto_id     TEXT NOT NULL,
    seccion_codigo TEXT NOT NULL,
    ubicacion_id   TEXT NOT NULL,
    fila           TEXT,
    numero         INTEGER,
    mesa           TEXT,
    capacidad      INTEGER NOT NULL DEFAULT 1 CHECK (capacidad > 0),
    PRIMARY KEY (recinto_id, ubicacion_id),
    FOREIGN KEY (recinto_id, seccion_codigo)
        REFERENCES secciones (recinto_id, codigo) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS eventos (
    id               TEXT PRIMARY KEY,
    organizador_id   TEXT NOT NULL REFERENCES organizadores (id),
    nombre           TEXT NOT NULL,
    categoria        TEXT,
    estado           TEXT NOT NULL,
    restriccion_edad INTEGER,
    atributos        JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS funciones (
    id         TEXT PRIMARY KEY,
    evento_id  TEXT NOT NULL REFERENCES eventos (id) ON DELETE CASCADE,
    recinto_id TEXT NOT NULL REFERENCES recintos (id),
    ciudad     TEXT,
    fecha_hora TIMESTAMPTZ,
    estado     TEXT
);

CREATE TABLE IF NOT EXISTS precios_funcion (
    funcion_id     TEXT NOT NULL REFERENCES funciones (id) ON DELETE CASCADE,
    seccion_codigo TEXT NOT NULL,
    precio         NUMERIC(12, 2) NOT NULL CHECK (precio >= 0),
    PRIMARY KEY (funcion_id, seccion_codigo)
);

CREATE TABLE IF NOT EXISTS reservas (
    id         TEXT PRIMARY KEY,
    funcion_id TEXT NOT NULL REFERENCES funciones (id),
    usuario_id TEXT NOT NULL REFERENCES usuarios (id),
    estado     TEXT NOT NULL CHECK (estado IN ('activa', 'pagada', 'cancelada', 'expirada')),
    creada_en  TIMESTAMPTZ,
    expira_en  TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS reserva_items (
    id             BIGSERIAL PRIMARY KEY,
    reserva_id     TEXT NOT NULL REFERENCES reservas (id) ON DELETE CASCADE,
    seccion_codigo TEXT NOT NULL,
    silla          TEXT,
    cantidad       INTEGER NOT NULL DEFAULT 1 CHECK (cantidad > 0)
);

CREATE TABLE IF NOT EXISTS ordenes (
    id              TEXT PRIMARY KEY,
    reserva_id      TEXT REFERENCES reservas (id),
    comprador_id    TEXT NOT NULL REFERENCES usuarios (id),
    funcion_id      TEXT NOT NULL REFERENCES funciones (id),
    organizador_id  TEXT REFERENCES organizadores (id),
    categoria       TEXT,
    edad_comprador  INTEGER,
    subtotal        NUMERIC(14, 2) NOT NULL DEFAULT 0,
    estado          TEXT NOT NULL,
    metodo_pago     TEXT,
    idempotency_key TEXT UNIQUE,
    fecha_creacion  TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS orden_items (
    id              BIGSERIAL PRIMARY KEY,
    orden_id        TEXT NOT NULL REFERENCES ordenes (id) ON DELETE CASCADE,
    seccion_codigo  TEXT NOT NULL,
    silla           TEXT,
    cantidad        INTEGER NOT NULL DEFAULT 1 CHECK (cantidad > 0),
    precio_unitario NUMERIC(12, 2) NOT NULL DEFAULT 0,
    subtotal        NUMERIC(14, 2) NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS boletas (
    id             TEXT PRIMARY KEY,
    codigo         TEXT NOT NULL UNIQUE,
    orden_id       TEXT NOT NULL REFERENCES ordenes (id),
    comprador_id   TEXT NOT NULL REFERENCES usuarios (id),
    funcion_id     TEXT NOT NULL REFERENCES funciones (id),
    seccion_codigo TEXT NOT NULL,
    silla          TEXT,
    cantidad       INTEGER NOT NULL DEFAULT 1,
    precio         NUMERIC(12, 2) NOT NULL DEFAULT 0,
    estado         TEXT NOT NULL CHECK (estado IN ('valida', 'usada', 'devuelta', 'anulada')),
    emitida_en     TIMESTAMPTZ,
    usada_en       TIMESTAMPTZ
);

-- Equivalente al índice único parcial de MongoDB: una silla no se vende dos veces.
CREATE UNIQUE INDEX IF NOT EXISTS boletas_silla_unica
    ON boletas (funcion_id, silla)
    WHERE estado IN ('valida', 'usada') AND silla IS NOT NULL;

CREATE TABLE IF NOT EXISTS devoluciones (
    id               TEXT PRIMARY KEY,
    orden_id         TEXT NOT NULL REFERENCES ordenes (id),
    boleta_id        TEXT NOT NULL REFERENCES boletas (id),
    comprador_id     TEXT NOT NULL REFERENCES usuarios (id),
    tipo             TEXT,
    motivo           TEXT,
    nueva_funcion_id TEXT REFERENCES funciones (id),
    monto            NUMERIC(12, 2) NOT NULL DEFAULT 0,
    estado           TEXT NOT NULL,
    solicitada_en    TIMESTAMPTZ,
    procesada_en     TIMESTAMPTZ
);

-- Sin llave foránea a boletas: se registran también intentos con códigos
-- inexistentes o alterados (reporte R-12 de fraude).
CREATE TABLE IF NOT EXISTS validaciones (
    id                TEXT PRIMARY KEY,
    boleta_id         TEXT,
    codigo_presentado TEXT,
    resultado         TEXT NOT NULL,
    puerta            TEXT,
    validador_id      TEXT,
    fecha             TIMESTAMPTZ
);

-- Índices equivalentes a los de MongoDB (app/core/database.py) y a los filtros de los reportes.
CREATE INDEX IF NOT EXISTS eventos_estado_categoria ON eventos (estado, categoria);
CREATE INDEX IF NOT EXISTS funciones_evento ON funciones (evento_id);
CREATE INDEX IF NOT EXISTS funciones_fecha ON funciones (fecha_hora);
CREATE INDEX IF NOT EXISTS reservas_funcion_estado ON reservas (funcion_id, estado, expira_en);
CREATE INDEX IF NOT EXISTS reservas_usuario ON reservas (usuario_id, creada_en DESC);
CREATE INDEX IF NOT EXISTS ordenes_fecha ON ordenes (fecha_creacion);
CREATE INDEX IF NOT EXISTS ordenes_organizador ON ordenes (organizador_id);
CREATE INDEX IF NOT EXISTS orden_items_orden ON orden_items (orden_id);
CREATE INDEX IF NOT EXISTS boletas_funcion_seccion ON boletas (funcion_id, seccion_codigo, estado);
CREATE INDEX IF NOT EXISTS boletas_orden ON boletas (orden_id);
CREATE INDEX IF NOT EXISTS validaciones_boleta ON validaciones (boleta_id, fecha DESC);
CREATE INDEX IF NOT EXISTS devoluciones_orden ON devoluciones (orden_id);
