import { describe, expect, it } from "vitest";
import { addRow, addSeatsToRow, addTable, buildNewZone, cleanSections, nextName, zoneUnits } from "./venueEdit";

const venue = cleanSections([
  { codigo: "NORTE", tipo: "numerada", filas: [{ fila: "1", sillas: 50 }, { fila: "2", sillas: 50 }], extra: "x" },
  { codigo: "ORIENTAL", tipo: "general", capacidad: 5000 },
  { codigo: "PRINCIPAL", tipo: "mesa", mesas: [{ mesa: "M1", capacidad: 6 }] },
]);

describe("ampliar recinto", () => {
  it("limpia las secciones a la forma que valida el backend", () => {
    expect(venue[0]).toEqual({ codigo: "NORTE", tipo: "numerada", filas: [{ fila: "1", sillas: 50 }, { fila: "2", sillas: 50 }] });
  });

  it("agrega sillas al final de una fila sin tocar las demás", () => {
    const next = addSeatsToRow(venue, "NORTE", "2", 10);
    expect(next[0].filas).toEqual([{ fila: "1", sillas: 50 }, { fila: "2", sillas: 60 }]);
    expect(next[1]).toBe(venue[1]);
    expect(() => addSeatsToRow(venue, "NORTE", "2", 0)).toThrow();
  });

  it("agrega filas y mesas nuevas sin duplicar nombres", () => {
    expect(addRow(venue, "NORTE", "3", 40)[0].filas.at(-1)).toEqual({ fila: "3", sillas: 40 });
    expect(() => addRow(venue, "NORTE", "1", 40)).toThrow(/ya existe/);
    expect(addTable(venue, "PRINCIPAL", "M2", 4)[2].mesas).toHaveLength(2);
    expect(() => addTable(venue, "PRINCIPAL", "M1", 4)).toThrow(/ya existe/);
  });

  it("propone el siguiente nombre de fila o mesa", () => {
    expect(nextName(["1", "2", "3"])).toBe("4");
    expect(nextName(["A", "B"])).toBe("C");
    expect(nextName(["M1", "M2"], { prefix: "M", numeric: true })).toBe("M3");
    expect(nextName([], { prefix: "M", numeric: true })).toBe("M1");
  });

  it("arma zonas nuevas y cuenta sus unidades", () => {
    const zone = buildNewZone({ codigo: "VIP", tipo: "numerada", filas: 3, sillasPorFila: 12 });
    expect(zone.filas.map((row) => row.fila)).toEqual(["A", "B", "C"]);
    expect(zoneUnits(zone)).toBe(36);
    expect(zoneUnits(buildNewZone({ codigo: "BAR", tipo: "mesa", mesas: 5, capacidadMesa: 4 }))).toBe(5);
  });
});

describe("zonas permitidas", () => {
  it("ofrece solo las zonas del mapa, sin SUR, y todas reconocidas por el plano", async () => {
    const { ZONE_OPTIONS } = await import("./venueEdit");
    const { fieldRank, slotHint } = await import("../components/SeatMap/layout");
    const codes = ZONE_OPTIONS.map((item) => item.codigo);
    expect(codes).toEqual(["VIP", "ORO", "PLATA", "NORTE", "ORIENTAL", "OCCIDENTAL"]);
    for (const code of codes) expect(fieldRank(code) != null || ["bottom", "left", "right"].includes(slotHint(code))).toBe(true);
  });
});
