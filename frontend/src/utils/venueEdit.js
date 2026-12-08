/*
  Ayudas para ampliar un recinto sin romper lo ya vendido.
  Solo se permiten AMPLIACIONES: nunca se quitan filas, sillas ni mesas, porque las
  boletas vendidas guardan ids como "NORTE-A-12" que deben seguir existiendo.
*/

export function normalizeCode(value) {
  return String(value || "").trim().toUpperCase().replace(/\s+/g, "_");
}

/* Deja cada sección con la forma exacta que valida el backend (SeccionSchema). */
export function cleanSection(section) {
  const codigo = section.codigo;
  if (section.tipo === "numerada") {
    return {
      codigo,
      tipo: "numerada",
      filas: (section.filas || []).map((row) => ({ fila: String(row.fila), sillas: Number(row.sillas) })),
    };
  }
  if (section.tipo === "mesa") {
    return {
      codigo,
      tipo: "mesa",
      mesas: (section.mesas || []).map((table) => ({ mesa: String(table.mesa), capacidad: Number(table.capacidad) })),
    };
  }
  return { codigo, tipo: "general", capacidad: Number(section.capacidad || 0) };
}

export function cleanSections(sections) {
  return (sections || []).map(cleanSection);
}

/* Siguiente nombre libre: "1","2" -> "3"; "A","B" -> "C"; si no, añade un sufijo. */
export function nextName(existing, { prefix = "", numeric = false } = {}) {
  const taken = new Set(existing.map(String));
  const last = existing.length ? String(existing[existing.length - 1]) : "";
  if (!last) return numeric ? `${prefix}1` : "A";
  const numberMatch = last.match(/^(.*?)(\d+)$/);
  if (numberMatch) {
    let n = Number(numberMatch[2]) + 1;
    while (taken.has(`${numberMatch[1]}${n}`)) n += 1;
    return `${numberMatch[1]}${n}`;
  }
  if (/^[A-Y]$/i.test(last)) {
    let code = last.toUpperCase().charCodeAt(0) + 1;
    while (code <= 90 && taken.has(String.fromCharCode(code))) code += 1;
    if (code <= 90) return String.fromCharCode(code);
  }
  let n = 2;
  while (taken.has(`${last}${n}`)) n += 1;
  return `${last}${n}`;
}

export function rowNames(count, start = "A") {
  const names = [];
  for (let i = 0; i < count; i += 1) names.push(i === 0 ? start : nextName(names));
  return names;
}

function replaceSection(sections, codigo, update) {
  let found = false;
  const next = sections.map((section) => {
    if (section.codigo !== codigo) return section;
    found = true;
    return update(section);
  });
  if (!found) throw new Error(`La sección ${codigo} ya no existe en el recinto.`);
  return next;
}

export function addSeatsToRow(sections, codigo, fila, amount) {
  const extra = Number(amount);
  if (!Number.isInteger(extra) || extra < 1) throw new Error("Indica cuántas sillas agregar (mínimo 1).");
  return replaceSection(sections, codigo, (section) => {
    if (section.tipo !== "numerada") throw new Error("Solo las zonas numeradas tienen filas.");
    if (!section.filas.some((row) => row.fila === fila)) throw new Error(`La fila ${fila} no existe.`);
    return { ...section, filas: section.filas.map((row) => (row.fila === fila ? { ...row, sillas: row.sillas + extra } : row)) };
  });
}

export function addRow(sections, codigo, fila, sillas) {
  const name = String(fila || "").trim();
  const seats = Number(sillas);
  if (!name) throw new Error("Escribe el nombre de la fila.");
  if (name.includes("-")) throw new Error("El nombre de la fila no puede llevar guiones.");
  if (!Number.isInteger(seats) || seats < 1) throw new Error("La fila debe tener al menos 1 silla.");
  return replaceSection(sections, codigo, (section) => {
    if (section.tipo !== "numerada") throw new Error("Solo las zonas numeradas tienen filas.");
    if (section.filas.some((row) => row.fila === name)) throw new Error(`La fila ${name} ya existe en ${codigo}.`);
    return { ...section, filas: [...section.filas, { fila: name, sillas: seats }] };
  });
}

export function addTable(sections, codigo, mesa, capacidad) {
  const name = String(mesa || "").trim();
  const seats = Number(capacidad);
  if (!name) throw new Error("Escribe el nombre de la mesa.");
  if (!Number.isInteger(seats) || seats < 1) throw new Error("La mesa debe tener capacidad de al menos 1.");
  return replaceSection(sections, codigo, (section) => {
    if (section.tipo !== "mesa") throw new Error("Solo las zonas de mesas tienen mesas.");
    if (section.mesas.some((table) => table.mesa === name)) throw new Error(`La mesa ${name} ya existe en ${codigo}.`);
    return { ...section, mesas: [...section.mesas, { mesa: name, capacidad: seats }] };
  });
}

/* Estructura de una zona nueva numerada o de mesas. */
export function buildNewZone({ codigo, tipo, filas = 1, sillasPorFila = 10, mesas = 1, capacidadMesa = 4 }) {
  if (tipo === "numerada") {
    const rows = Number(filas), seats = Number(sillasPorFila);
    if (!Number.isInteger(rows) || rows < 1 || !Number.isInteger(seats) || seats < 1) {
      throw new Error("Indica filas y sillas por fila (mínimo 1).");
    }
    return { codigo, tipo, filas: rowNames(rows).map((fila) => ({ fila, sillas: seats })) };
  }
  if (tipo === "mesa") {
    const count = Number(mesas), seats = Number(capacidadMesa);
    if (!Number.isInteger(count) || count < 1 || !Number.isInteger(seats) || seats < 1) {
      throw new Error("Indica número de mesas y capacidad (mínimo 1).");
    }
    return { codigo, tipo, mesas: Array.from({ length: count }, (_, i) => ({ mesa: `M${i + 1}`, capacidad: seats })) };
  }
  throw new Error("Tipo de zona no soportado.");
}

export function zoneUnits(section) {
  if (section.tipo === "numerada") return (section.filas || []).reduce((sum, row) => sum + Number(row.sillas || 0), 0);
  if (section.tipo === "mesa") return (section.mesas || []).length;
  return Number(section.capacidad || 0);
}

/*
  Zonas que se pueden agregar a un recinto. Se eligen de una lista (no se escriben)
  para que el código coincida siempre con el mapa de sillas: VIP, ORO y PLATA van en
  el campo, cerca del escenario; NORTE, ORIENTAL y OCCIDENTAL son las tribunas.
  SUR no está porque queda detrás del escenario.
*/
export const ZONE_OPTIONS = [
  { codigo: "VIP", grupo: "Campo (cerca del escenario)", tipo: "numerada" },
  { codigo: "ORO", grupo: "Campo (cerca del escenario)", tipo: "numerada" },
  { codigo: "PLATA", grupo: "Campo (cerca del escenario)", tipo: "numerada" },
  { codigo: "NORTE", grupo: "Tribunas", tipo: "numerada" },
  { codigo: "ORIENTAL", grupo: "Tribunas", tipo: "general" },
  { codigo: "OCCIDENTAL", grupo: "Tribunas", tipo: "general" },
];

export const zoneOption = (codigo) => ZONE_OPTIONS.find((item) => item.codigo === codigo) || null;
