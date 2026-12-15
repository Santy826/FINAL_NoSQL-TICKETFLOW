const REPORT_COLUMN_PRIORITY = {
  occupancy: [
    "funcionId",
    "seccion",
    "capacidad",
    "vendidas",
    "reservadas",
    "ocupadas",
    "disponibles",
    "ocupacionPorcentaje",
  ],
  "inventory-value": [
    "funcionId",
    "seccion",
    "precio",
    "vendidas",
    "reservadas",
    "disponibles",
    "valorInventario",
  ],
  sales: ["fecha", "boletas", "ordenes", "ingresos"],
  organizers: ["organizador", "nit", "comision", "eventos"],
  "show-availability": [
    "nombreEvento",
    "funcionId",
    "ciudad",
    "fechaHora",
    "recinto",
    "capacidad",
    "vendidas",
    "reservadas",
    "ocupadas",
    "disponibles",
    "ocupacionPorcentaje",
    "secciones",
  ],
  "sales-by-type": ["categoria", "boletas", "ingresos", "porEdad"],
  "top-seats": ["seccion", "silla", "ventas"],
  revenue: ["organizador", "ventasBrutas", "reembolsos", "ingresoNeto"],
  "low-sales": [
    "nombre",
    "funcionId",
    "fechaHora",
    "capacidad",
    "vendidas",
    "reservadas",
    "disponibles",
    "ocupacionPorcentaje",
  ],
  refunds: ["estado", "cantidad", "monto"],
  "fraud-attempts": ["evento", "puerta", "resultado", "intentos"],
  "attendance-functions": ["funcionId", "vendidas", "asistentes", "inasistentes"],
  "attendance-gates": ["funcionId", "puerta", "franjaHoraria", "asistentes"],
};

function isRecord(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function flattenReportRows(reportName, data) {
  return data.map((row) => {
    if (!isRecord(row)) return { resultado: row };

    if (reportName === "top-seats" && isRecord(row._id)) {
      return { seccion: row._id.seccion, silla: row._id.silla, ventas: row.ventas };
    }
    if (reportName === "sales") {
      return { fecha: row.fecha || row._id, boletas: row.boletas, ordenes: row.ordenes, ingresos: row.ingresos };
    }
    if (reportName === "organizers") {
      return {
        organizador: row.razonSocial || row._id,
        nit: row.nit,
        comision: row.comision,
        eventos: row.eventos,
      };
    }
    if (reportName === "sales-by-type") {
      return {
        categoria: row.categoria || row._id,
        boletas: row.boletas,
        ingresos: row.ingresos,
        porEdad: row.porEdad,
      };
    }
    if (reportName === "revenue") {
      return {
        organizador: row.organizador?.razonSocial || row.organizadorId || row._id,
        ventasBrutas: row.ventasBrutas,
        reembolsos: row.reembolsos,
        ingresoNeto: row.ingresoNeto,
      };
    }
    if (reportName === "refunds") {
      return { estado: row.estado || row._id, cantidad: row.cantidad, monto: row.monto };
    }
    if (reportName === "fraud-attempts" && isRecord(row._id)) {
      return {
        evento: row._id.evento || row._id.eventoId || "Evento no disponible",
        puerta: row._id.puerta,
        resultado: row._id.resultado,
        intentos: row.intentos,
      };
    }

    return Object.fromEntries(
      Object.entries(row).filter(([key]) => !["_id", "organizador"].includes(key)),
    );
  });
}

export function attendanceReportSections(data) {
  const result = Array.isArray(data) && isRecord(data[0]) ? data[0] : {};
  return [
    { key: "porFuncion", label: "Por función", rows: Array.isArray(result.porFuncion) ? result.porFuncion : [] },
    { key: "porPuerta", label: "Por puerta y hora", rows: Array.isArray(result.porPuerta) ? result.porPuerta : [] },
  ];
}

export function reportColumns(reportName, rows) {
  const available = [...new Set(rows.flatMap((row) => Object.keys(row)))];
  const priority = REPORT_COLUMN_PRIORITY[reportName] || [];
  return [
    ...priority.filter((column) => available.includes(column)),
    ...available.filter((column) => !priority.includes(column)),
  ];
}
