import { describe, expect, it } from "vitest";
import {
  countByState,
  effectiveState,
  formatCountdown,
  latestActiveReservation,
  reservationItemsToCart,
  reservationStateLabel,
  reservationTotal,
} from "./reservations";

const NOW = Date.parse("2027-01-01T12:00:00Z");
const future = "2027-01-01T12:05:00Z";
const past = "2027-01-01T11:55:00Z";

describe("reservation helpers", () => {
  it("traduce los estados y deja pasar los desconocidos", () => {
    expect(reservationStateLabel("pagada")).toBe("Pagada");
    expect(reservationStateLabel("otro")).toBe("otro");
  });

  it("trata como expirada una reserva activa vencida", () => {
    expect(effectiveState({ estado: "activa", expiraEn: past }, NOW)).toBe("expirada");
    expect(effectiveState({ estado: "activa", expiraEn: future }, NOW)).toBe("activa");
    expect(effectiveState({ estado: "pagada", expiraEn: past }, NOW)).toBe("pagada");
  });

  it("cuenta reservas por estado", () => {
    const counts = countByState([
      { estado: "activa", expiraEn: future },
      { estado: "activa", expiraEn: past },
      { estado: "pagada" },
      { estado: "cancelada" },
    ], NOW);
    expect(counts).toEqual({ todas: 4, activa: 1, pagada: 1, cancelada: 1, expirada: 1 });
  });

  it("convierte ítems a carrito y calcula el total con los precios de la función", () => {
    const reservation = {
      items: [
        { seccion: "NORTE", silla: "NORTE-A-1", cantidad: 1 },
        { seccion: "GENERAL", silla: null, cantidad: 3 },
      ],
    };
    const prices = { NORTE: 250000, GENERAL: 80000 };
    expect(reservationItemsToCart(reservation, prices)).toEqual([
      { seccion: "NORTE", silla: "NORTE-A-1", cantidad: 1, precioUnitario: 250000, etiqueta: "NORTE-A-1" },
      { seccion: "GENERAL", silla: null, cantidad: 3, precioUnitario: 80000, etiqueta: "Zona GENERAL" },
    ]);
    expect(reservationTotal(reservation, prices)).toBe(490000);
  });

  it("elige la reserva activa vigente más reciente", () => {
    const list = [
      { _id: "vieja", estado: "activa", expiraEn: future, creadaEn: "2027-01-01T11:51:00Z" },
      { _id: "nueva", estado: "activa", expiraEn: future, creadaEn: "2027-01-01T11:58:00Z" },
      { _id: "vencida", estado: "activa", expiraEn: past, creadaEn: "2027-01-01T11:59:00Z" },
      { _id: "pagada", estado: "pagada", expiraEn: future, creadaEn: "2027-01-01T11:59:30Z" },
    ];
    expect(latestActiveReservation(list, NOW)._id).toBe("nueva");
    expect(latestActiveReservation([], NOW)).toBeNull();
  });

  it("formatea la cuenta regresiva", () => {
    expect(formatCountdown(125)).toBe("02:05");
    expect(formatCountdown(-3)).toBe("00:00");
  });
});
