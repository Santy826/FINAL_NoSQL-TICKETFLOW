/*
  Genera la forma del recinto a partir de la disponibilidad que entrega el backend
  (GET /api/v1/shows/{id}/availability) y los precios de la función.

  - Secciones "numerada": tribunas curvas (arcos) con una silla por cada id que
    devuelve el backend ("CODIGO-FILA-NUMERO"), agrupadas por fila.
  - Secciones "general": zonas de pie. Si el nombre sugiere un costado
    (ORIENTAL, OCCIDENTAL, NORTE, SUR...) se dibujan como tribuna curva; si no, en el piso.
  - Secciones "mesa": mesas en el piso (cada mesa se reserva completa, como en el backend).
  - Zonas de privilegio (VIP, ORO, PLATA...): van en el campo, apiladas desde el
    escenario hacia atrás según su rango (VIP la más cerca), con filas rectas mirando
    al escenario. Alrededor quedan las tribunas NORTE, ORIENTAL y OCCIDENTAL.
  - SUR queda detrás del escenario: solo se dibuja ahí si el recinto la trae; ninguna
    zona sin costado definido se manda automáticamente a ese lugar.

  Ángulos: 0° derecha, 90° abajo. El escenario está arriba.
*/

export const CENTER = { x: 500, y: 330 };
export const FLOOR = { x: 345, y: 94, w: 310, h: 418 };
export const STAGE = { label: "ESCENARIO", x: 410, y: 104, w: 180, h: 44 };

export const ROW_GAP = 11;
export const GAP = 10;
const RING_GAP = 22;
const GENERAL_DEPTH = 30;
const FIELD_HEAD = 14; // espacio para el nombre de la zona en el campo

const SLOTS = {
  bottom: { a0: 55, a1: 125, r: 255 },
  left: { a0: 140, a1: 220, r: 255 },
  right: { a0: -40, a1: 40, r: 255 },
  top: { a0: 235, a1: 305, r: 285 },
};
// Detrás del escenario ("top") no se ubica nada automáticamente.
const FILL_ORDER = ["bottom", "left", "right"];
const HINTS = [
  ["left", ["ORIENT", "IZQ"]],
  ["right", ["OCCIDENT", "DERECH"]],
  ["top", ["SUR"]],
  ["bottom", ["NORTE", "PLATEA", "BALCON", "GALERIA", "PALCO", "PREFER"]],
];

// Zonas del campo, de la más cercana al escenario a la más lejana.
const FIELD_TIERS = [
  ["VIP", "PLATINO", "PLATINUM", "DIAMANTE", "PREMIUM"],
  ["ORO", "GOLD"],
  ["PLATA", "SILVER"],
  ["BRONCE", "BRONZE"],
  ["CAMPO", "PISTA", "GRAMILLA"],
];

export const PALETTE = [
  "#e5364b", "#f2cf2c", "#8064cc", "#f28c28", "#22a093",
  "#4fb3e8", "#9ccc3c", "#e0a21f", "#3fae5a", "#4767c9", "#a7b7cb",
];
const NO_PRICE = "#64748b";

const rad = (a) => (a * Math.PI) / 180;
const deg = (r) => (r * 180) / Math.PI;

export function point(r, a, c = CENTER) {
  return [c.x + r * Math.cos(rad(a)), c.y + r * Math.sin(rad(a))];
}

export function sectorPath(r0, r1, a0, a1, c = CENTER) {
  const [x0, y0] = point(r0, a0, c), [x1, y1] = point(r0, a1, c);
  const [x2, y2] = point(r1, a1, c), [x3, y3] = point(r1, a0, c);
  const large = a1 - a0 > 180 ? 1 : 0;
  return `M${x0} ${y0}A${r0} ${r0} 0 ${large} 1 ${x1} ${y1}L${x2} ${y2}A${r1} ${r1} 0 ${large} 0 ${x3} ${y3}Z`;
}

function normalize(text) {
  return String(text || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toUpperCase();
}

/* Rango en el campo (0 = junto al escenario) o null si no es zona de campo.
   Se compara por palabras para que "CORONA" no cuente como "ORO". */
export function fieldRank(code) {
  const words = normalize(code).split(/[^A-Z0-9]+/).filter(Boolean);
  const rank = FIELD_TIERS.findIndex((names) => names.some((name) => words.includes(name)));
  return rank < 0 ? null : rank;
}

export function slotHint(code) {
  const name = normalize(code);
  const hit = HINTS.find(([, words]) => words.some((word) => name.includes(word)));
  return hit ? hit[0] : null;
}

/* "NORTE-1-15" -> { row: "1", num: "15" }  ·  "PRINCIPAL-M3" -> { row: "", num: "M3" } */
export function splitSeatId(id, code) {
  const value = String(id || "");
  const rest = code && value.startsWith(`${code}-`) ? value.slice(code.length + 1) : value;
  const cut = rest.lastIndexOf("-");
  return cut < 0 ? { row: "", num: rest } : { row: rest.slice(0, cut), num: rest.slice(cut + 1) };
}

function groupRows(section) {
  const rows = [];
  const byRow = new Map();
  for (const seat of section.sillas || []) {
    const { row, num } = splitSeatId(seat.silla, section.seccion);
    if (!byRow.has(row)) {
      const entry = { fila: row, seats: [] };
      byRow.set(row, entry);
      rows.push(entry);
    }
    byRow.get(row).seats.push({ ...seat, row, num });
  }
  return rows;
}

function placeArcSeats(s, rows, slot) {
  const mid = (slot.a0 + slot.a1) / 2;
  const span = slot.a1 - slot.a0;
  let minA = mid, maxA = mid;
  const seats = [];
  rows.forEach((row, i) => {
    const r = s.r0 + ROW_GAP * (i + 0.5);
    const n = row.seats.length;
    const step = Math.min(span / n, deg(GAP / r));
    const start = mid - (step * (n - 1)) / 2;
    const scale = Math.min(1, (r * rad(step)) / GAP);
    row.seats.forEach((seat, j) => {
      const a = start + step * j;
      const [x, y] = point(r, a);
      seats.push({ ...seat, sectionId: s.id, x, y, rot: a - 90, scale });
    });
    minA = Math.min(minA, start - step / 2);
    maxA = Math.max(maxA, start + step * (n - 0.5));
  });
  return { seats, a0: minA, a1: maxA };
}

function placeTables(s) {
  const tables = s.raw.sillas || [];
  const n = tables.length;
  if (!n) return [];
  const top = s.y + 16, h = s.h - 20;
  const cols = Math.max(1, Math.ceil(Math.sqrt((n * s.w) / Math.max(h, 1))));
  const rows = Math.ceil(n / cols);
  const cw = s.w / cols, ch = h / rows;
  const radius = Math.max(4, Math.min(14, Math.min(cw, ch) * 0.32));
  return tables.map((table, i) => {
    const { num } = splitSeatId(table.silla, s.id);
    const col = i % cols, row = Math.floor(i / cols);
    const inRow = Math.min(cols, n - row * cols);
    const ox = s.x + (s.w - inRow * cw) / 2;
    return {
      ...table, row: "", num, sectionId: s.id,
      x: ox + cw * (col + 0.5), y: top + ch * (row + 0.5), radius,
    };
  });
}

// Filas rectas de cara al escenario, centradas en el rectángulo de la zona.
function placeFieldSeats(s, rows, k) {
  const gap = GAP * k, rowGap = ROW_GAP * k;
  const width = s.w - 12;
  const seats = [];
  rows.forEach((row, i) => {
    const n = row.seats.length;
    const step = Math.min(gap, width / Math.max(n, 1));
    const scale = step / GAP;
    const start = s.x + s.w / 2 - (step * (n - 1)) / 2;
    const y = s.y + FIELD_HEAD * k + rowGap * (i + 0.5);
    row.seats.forEach((seat, j) => {
      seats.push({ ...seat, sectionId: s.id, x: start + step * j, y, rot: 0, scale });
    });
  });
  return seats;
}

function bounds(sections) {
  let x0 = FLOOR.x, y0 = FLOOR.y, x1 = FLOOR.x + FLOOR.w, y1 = FLOOR.y + FLOOR.h;
  const grow = (x, y) => { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); };
  for (const s of sections) {
    if (s.kind !== "arc") continue;
    const outer = s.r1 + 22;
    for (let a = s.a0; a <= s.a1 + 0.01; a += Math.max(1, (s.a1 - s.a0) / 12)) {
      grow(...point(s.r0 - 6, a));
      grow(...point(outer, a));
    }
  }
  const pad = 18;
  return { x: x0 - pad, y: y0 - pad, w: x1 - x0 + pad * 2, h: y1 - y0 + pad * 2 };
}

export function buildLayout(secciones = [], precios = {}) {
  const prices = precios || {};
  const priceOf = (code) => (prices[code] == null ? null : Number(prices[code]));

  const ranked = [...secciones].sort((a, b) => (priceOf(b.seccion) ?? -1) - (priceOf(a.seccion) ?? -1));
  const colors = new Map();
  ranked.forEach((s, i) => colors.set(s.seccion, priceOf(s.seccion) == null ? NO_PRICE : PALETTE[i % PALETTE.length]));

  const used = { bottom: 0, left: 0, right: 0, top: 0 };
  const nextR = Object.fromEntries(Object.entries(SLOTS).map(([key, slot]) => [key, slot.r]));
  const sections = [];
  const floorItems = [];

  for (const raw of secciones) {
    const base = {
      id: raw.seccion,
      tier: raw.seccion,
      type: raw.tipo,
      price: priceOf(raw.seccion),
      color: colors.get(raw.seccion),
      available: Number(raw.disponibles || 0),
      capacity: Number(raw.capacidad || 0),
      reserved: Number(raw.reservadas || 0),
      sold: Number(raw.vendidas || 0),
      raw,
      seats: [],
    };
    const hint = slotHint(raw.seccion);
    const rank = fieldRank(raw.seccion);

    if (rank != null) {
      floorItems.push({ ...base, rank });
    } else if (raw.tipo === "numerada") {
      const slotKey = hint || FILL_ORDER.reduce((best, key) => (used[key] < used[best] ? key : best), FILL_ORDER[0]);
      used[slotKey] += 1;
      const rows = groupRows(raw);
      const r0 = nextR[slotKey];
      const r1 = r0 + Math.max(1, rows.length) * ROW_GAP;
      nextR[slotKey] = r1 + RING_GAP;
      const s = { ...base, kind: "arc", slot: slotKey, r0, r1 };
      const placed = placeArcSeats(s, rows, SLOTS[slotKey]);
      sections.push({ ...s, seats: placed.seats, a0: placed.a0, a1: placed.a1 });
    } else if (raw.tipo === "general" && hint) {
      used[hint] += 1;
      const r0 = nextR[hint];
      const r1 = r0 + GENERAL_DEPTH;
      nextR[hint] = r1 + RING_GAP;
      sections.push({ ...base, kind: "arc", slot: hint, r0, r1, a0: SLOTS[hint].a0, a1: SLOTS[hint].a1 });
    } else {
      floorItems.push({ ...base, rank: FIELD_TIERS.length });
    }
  }

  // Campo: debajo del escenario. Primero las zonas de privilegio por rango (VIP, ORO,
  // PLATA...), y dentro del mismo rango la más cara adelante; luego mesas y otras zonas.
  floorItems.sort((a, b) => a.rank - b.rank || (b.price ?? -1) - (a.price ?? -1));
  const area = { x: FLOOR.x + 10, y: STAGE.y + STAGE.h + 12, w: FLOOR.w - 20 };
  area.h = FLOOR.y + FLOOR.h - 10 - area.y;
  const gap = 8;
  const rowsOf = new Map(floorItems.map((item) => [item.id, item.type === "numerada" ? groupRows(item.raw) : null]));
  const natural = (item) => {
    if (item.type === "numerada") return FIELD_HEAD + Math.max(1, rowsOf.get(item.id).length) * ROW_GAP + 6;
    if (item.type === "mesa") return 96;
    return 46;
  };
  const wanted = floorItems.reduce((sum, item) => sum + natural(item), 0);
  const free = area.h - gap * Math.max(0, floorItems.length - 1);
  const k = wanted > free ? free / wanted : 1;
  let y = area.y;
  floorItems.forEach((item) => {
    const h = natural(item) * k;
    const s = { ...item, kind: "rect", x: area.x, y, w: area.w, h };
    if (item.type === "mesa") s.seats = placeTables(s);
    if (item.type === "numerada") s.seats = placeFieldSeats(s, rowsOf.get(item.id), k);
    sections.push(s);
    y += h + gap;
  });
  const fieldFree = { y, h: area.y + area.h - y };

  // La tribuna más externa de cada costado lleva la etiqueta más grande.
  for (const s of sections) {
    if (s.kind === "arc") s.outer = !sections.some((o) => o.kind === "arc" && o.slot === s.slot && o.r0 > s.r1);
  }

  return { center: CENTER, floor: FLOOR, stage: STAGE, view: bounds(sections), sections, hasFloorItems: floorItems.length > 0, fieldFree };
}
