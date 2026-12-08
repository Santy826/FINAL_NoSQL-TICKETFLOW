import { describe, expect, it } from "vitest";
import { buildLayout, fieldRank, slotHint, splitSeatId } from "./layout";

const seats = (code, rows) =>
  rows.flatMap(([fila, n]) =>
    Array.from({ length: n }, (_, i) => ({ silla: `${code}-${fila}-${i + 1}`, estado: "libre" })));

// Misma forma que GET /api/v1/shows/fn_rock_01/availability con el seed.
const stadium = [
  { seccion: "NORTE", tipo: "numerada", capacidad: 150, disponibles: 150, sillas: seats("NORTE", [["1", 50], ["2", 50], ["3", 50]]) },
  { seccion: "ORIENTAL", tipo: "general", capacidad: 5000, disponibles: 5000 },
  { seccion: "OCCIDENTAL", tipo: "general", capacidad: 3000, disponibles: 3000 },
];
const stadiumPrices = { NORTE: 250000, ORIENTAL: 80000, OCCIDENTAL: 120000 };

describe("layout del mapa de sillas", () => {
  it("separa sección, fila y número del id que genera el backend", () => {
    expect(splitSeatId("NORTE-1-15", "NORTE")).toEqual({ row: "1", num: "15" });
    expect(splitSeatId("PRINCIPAL-M3", "PRINCIPAL")).toEqual({ row: "", num: "M3" });
  });

  it("ubica las tribunas según el nombre de la sección", () => {
    expect(slotHint("ORIENTAL")).toBe("left");
    expect(slotHint("Occidental")).toBe("right");
    expect(slotHint("NORTE")).toBe("bottom");
    expect(slotHint("SUR")).toBe("top");
    expect(slotHint("PRINCIPAL")).toBeNull();
  });

  it("dibuja una silla por cada silla del backend, con su id exacto", () => {
    const layout = buildLayout(stadium, stadiumPrices);
    const norte = layout.sections.find((s) => s.id === "NORTE");
    expect(norte.kind).toBe("arc");
    expect(norte.seats).toHaveLength(150);
    expect(norte.seats[0]).toMatchObject({ silla: "NORTE-1-1", row: "1", num: "1", estado: "libre" });
    const oriental = layout.sections.find((s) => s.id === "ORIENTAL");
    expect(oriental).toMatchObject({ kind: "arc", type: "general", slot: "left", available: 5000, price: 80000 });
    expect(layout.view.w).toBeGreaterThan(0);
  });

  it("pone mesas en el piso y marca secciones sin precio", () => {
    const layout = buildLayout([
      { seccion: "PRINCIPAL", tipo: "mesa", capacidad: 5, disponibles: 5, sillas: ["M1", "M2", "M3"].map((m) => ({ silla: `PRINCIPAL-${m}`, estado: "libre" })) },
      { seccion: "VIP", tipo: "numerada", capacidad: 10, disponibles: 10, sillas: seats("VIP", [["A", 10]]) },
    ], { PRINCIPAL: 150000 });
    const mesa = layout.sections.find((s) => s.id === "PRINCIPAL");
    expect(mesa.kind).toBe("rect");
    expect(mesa.seats.map((t) => t.num)).toEqual(["M1", "M2", "M3"]);
    const vip = layout.sections.find((s) => s.id === "VIP");
    expect(vip.price).toBeNull();
    expect(vip.seats).toHaveLength(10);
  });

  it("reconoce las zonas de campo por palabra completa", () => {
    expect(fieldRank("VIP")).toBe(0);
    expect(fieldRank("palco_vip")).toBe(0);
    expect(fieldRank("Oro")).toBe(1);
    expect(fieldRank("PLATA")).toBe(2);
    expect(fieldRank("CORONA")).toBeNull();
    expect(fieldRank("ORIENTAL")).toBeNull();
  });

  it("pone VIP, ORO y PLATA en el campo, de cerca a lejos del escenario", () => {
    const layout = buildLayout([
      ...stadium,
      { seccion: "PLATA", tipo: "numerada", capacidad: 60, disponibles: 60, sillas: seats("PLATA", [["1", 30], ["2", 30]]) },
      { seccion: "VIP", tipo: "numerada", capacidad: 40, disponibles: 40, sillas: seats("VIP", [["1", 20], ["2", 20]]) },
      { seccion: "ORO", tipo: "general", capacidad: 500, disponibles: 500 },
    ], { ...stadiumPrices, VIP: 500000, ORO: 350000, PLATA: 300000 });
    const byId = (id) => layout.sections.find((s) => s.id === id);
    const [vip, oro, plata] = ["VIP", "ORO", "PLATA"].map(byId);
    for (const zone of [vip, oro, plata]) {
      expect(zone.kind).toBe("rect");
      expect(zone.x).toBeGreaterThanOrEqual(layout.floor.x);
      expect(zone.x + zone.w).toBeLessThanOrEqual(layout.floor.x + layout.floor.w);
      expect(zone.y).toBeGreaterThan(layout.stage.y + layout.stage.h);
    }
    expect(vip.y).toBeLessThan(oro.y);
    expect(oro.y).toBeLessThan(plata.y);
    expect(plata.y + plata.h).toBeLessThanOrEqual(layout.floor.y + layout.floor.h);
    expect(vip.seats).toHaveLength(40);
    for (const seat of [...vip.seats, ...plata.seats]) {
      const zone = seat.sectionId === "VIP" ? vip : plata;
      expect(seat.x).toBeGreaterThan(zone.x);
      expect(seat.x).toBeLessThan(zone.x + zone.w);
      expect(seat.y).toBeGreaterThan(zone.y);
      expect(seat.y).toBeLessThan(zone.y + zone.h);
    }
  });

  it("no manda zonas sin costado detrás del escenario", () => {
    const layout = buildLayout(["A", "B", "C", "D", "E"].map((code) => (
      { seccion: code, tipo: "numerada", capacidad: 5, disponibles: 5, sillas: seats(code, [["1", 5]]) })), {});
    expect(layout.sections.every((s) => s.slot !== "top")).toBe(true);
  });

  it("encoge las zonas del campo si no caben", () => {
    const big = ["VIP", "ORO", "PLATA"].map((code) => ({
      seccion: code, tipo: "numerada", capacidad: 400, disponibles: 400,
      sillas: seats(code, Array.from({ length: 12 }, (_, i) => [String(i + 1), 40])),
    }));
    const layout = buildLayout(big, {});
    const last = layout.sections.find((s) => s.id === "PLATA");
    expect(last.y + last.h).toBeLessThanOrEqual(layout.floor.y + layout.floor.h);
    expect(Math.max(...last.seats.map((x) => x.y))).toBeLessThan(last.y + last.h);
  });
});
