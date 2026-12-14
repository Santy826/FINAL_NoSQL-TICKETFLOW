import { secondsUntil } from "./cart";

export const RESERVATION_STATES = [
  ["activa", "Activa"],
  ["pagada", "Pagada"],
  ["cancelada", "Cancelada"],
  ["expirada", "Expirada"],
];

const STATE_LABELS = Object.fromEntries(RESERVATION_STATES);

export function reservationStateLabel(estado) {
  return STATE_LABELS[estado] || estado || "Desconocido";
}

/** Una reserva "activa" cuyo plazo ya pasó se muestra como expirada. */
export function effectiveState(reservation, now = Date.now()) {
  if (reservation?.estado === "activa" && secondsUntil(reservation.expiraEn, now) === 0) {
    return "expirada";
  }
  return reservation?.estado;
}

export function countByState(reservations, now = Date.now()) {
  const counts = { todas: reservations.length };
  RESERVATION_STATES.forEach(([estado]) => { counts[estado] = 0; });
  reservations.forEach((reservation) => {
    const estado = effectiveState(reservation, now);
    counts[estado] = (counts[estado] || 0) + 1;
  });
  return counts;
}

/** Convierte los ítems de una reserva al formato del carrito de App.jsx. */
export function reservationItemsToCart(reservation, prices = {}) {
  return (reservation?.items || []).map((item) => {
    const precioUnitario = Number(prices?.[item.seccion] || 0);
    return item.silla
      ? { seccion: item.seccion, silla: item.silla, cantidad: 1, precioUnitario, etiqueta: item.silla }
      : {
        seccion: item.seccion,
        silla: null,
        cantidad: Number(item.cantidad || 0),
        precioUnitario,
        etiqueta: `Zona ${item.seccion}`,
      };
  });
}

export function reservationTotal(reservation, prices = {}) {
  return reservationItemsToCart(reservation, prices).reduce(
    (sum, item) => sum + item.precioUnitario * (item.silla ? 1 : item.cantidad),
    0,
  );
}

/** La reserva activa más reciente que todavía no vence (para recuperar el carrito). */
export function latestActiveReservation(reservations, now = Date.now()) {
  return [...(reservations || [])]
    .filter((reservation) => effectiveState(reservation, now) === "activa")
    .sort((a, b) => String(b.creadaEn || "").localeCompare(String(a.creadaEn || "")))[0] || null;
}

export function formatCountdown(seconds) {
  const safe = Math.max(0, Number(seconds || 0));
  return `${String(Math.floor(safe / 60)).padStart(2, "0")}:${String(safe % 60).padStart(2, "0")}`;
}
