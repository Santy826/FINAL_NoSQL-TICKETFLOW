import * as React from "react";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../services/api";
import { formatMoney, secondsUntil } from "../utils/cart";
import {
  countByState,
  effectiveState,
  formatCountdown,
  RESERVATION_STATES,
  reservationStateLabel,
  reservationTotal,
} from "../utils/reservations";

const STAFF_ROLES = ["administrador", "organizador"];

function formatDate(value) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? String(value)
    : date.toLocaleString("es-CO", { dateStyle: "medium", timeStyle: "short" });
}

/*
  Panel de estados de reserva.
  - Cualquier usuario ve sus reservas (activa, pagada, cancelada, expirada).
  - Administrador y organizador pueden cambiar a "Todas" (el organizador ve las de sus eventos).
  - Una reserva activa propia se puede retomar en el carrito o cancelar.
*/
export default function ReservationsPanel({ role, userId, onResume, onGoTickets, onMessage, onRequestError }) {
  const isStaff = STAFF_ROLES.includes(role);
  const [scope, setScope] = useState("mias");
  const [stateFilter, setStateFilter] = useState("todas");
  const [functionFilter, setFunctionFilter] = useState("");
  const [reservations, setReservations] = useState([]);
  const [loading, setLoading] = useState(false);
  const [now, setNow] = useState(Date.now());
  const requestId = useRef(0);

  async function load() {
    const current = ++requestId.current;
    setLoading(true);
    try {
      const params = { alcance: scope };
      if (scope === "todas" && functionFilter.trim()) params.funcion_id = functionFilter.trim();
      const { data } = await api.listReservations(params);
      if (current === requestId.current) setReservations(Array.isArray(data) ? data : []);
    } catch (error) {
      if (current === requestId.current) {
        setReservations([]);
        onMessage?.(onRequestError ? onRequestError(error) : error.message);
      }
    } finally {
      if (current === requestId.current) setLoading(false);
    }
  }

  useEffect(() => { load(); }, [scope]); // eslint-disable-line react-hooks/exhaustive-deps

  // Reloj para las cuentas regresivas; cuando una reserva vence se recarga la lista
  // para mostrar el estado que confirma el servidor.
  const hasActive = reservations.some((reservation) => reservation.estado === "activa");
  useEffect(() => {
    if (!hasActive) return undefined;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [hasActive]);

  const expiredLocally = reservations.some(
    (reservation) => reservation.estado === "activa" && secondsUntil(reservation.expiraEn, now) === 0,
  );
  useEffect(() => {
    if (expiredLocally && !loading) load();
  }, [expiredLocally]); // eslint-disable-line react-hooks/exhaustive-deps

  const counts = useMemo(() => countByState(reservations, now), [reservations, now]);
  const visible = useMemo(
    () => reservations.filter((reservation) => stateFilter === "todas" || effectiveState(reservation, now) === stateFilter),
    [reservations, stateFilter, now],
  );

  async function cancel(reservation) {
    try {
      await api.cancelReservation(reservation._id);
      onMessage?.(`Reserva ${reservation._id} cancelada.`);
      await load();
    } catch (error) {
      onMessage?.(onRequestError ? onRequestError(error) : error.message);
      load();
    }
  }

  return (
    <section className="panel">
      <div className="section-heading">
        <h2>{scope === "todas" ? "Estados de reserva" : "Mis reservas"}</h2>
        <div className="reservation-actions">
          {isStaff && (
            <div className="sm-seg">
              <button type="button" className={scope === "mias" ? "on" : ""} onClick={() => setScope("mias")}>Mías</button>
              <button type="button" className={scope === "todas" ? "on" : ""} onClick={() => setScope("todas")}>
                {role === "organizador" ? "De mis eventos" : "Todas"}
              </button>
            </div>
          )}
          <button type="button" onClick={load} disabled={loading}>{loading ? "Cargando..." : "Actualizar"}</button>
        </div>
      </div>

      <div className="reservation-filters" role="tablist" aria-label="Filtrar por estado">
        {[["todas", "Todas"], ...RESERVATION_STATES].map(([estado, label]) => (
          <button
            type="button"
            role="tab"
            aria-selected={stateFilter === estado}
            key={estado}
            className={`state-chip ${estado} ${stateFilter === estado ? "on" : ""}`}
            onClick={() => setStateFilter(estado)}
          >
            {label} <b>{counts[estado] || 0}</b>
          </button>
        ))}
        {scope === "todas" && (
          <form className="reservation-function-filter" onSubmit={(event) => { event.preventDefault(); load(); }}>
            <input
              value={functionFilter}
              onChange={(event) => setFunctionFilter(event.target.value)}
              placeholder="ID de función, ej. fn_rock_01"
              aria-label="Filtrar por función"
            />
            <button type="submit">Filtrar</button>
          </form>
        )}
      </div>

      {loading && !reservations.length ? (
        <p className="empty">Cargando reservas...</p>
      ) : (
        <div className="sales-grid">
          {visible.map((reservation) => {
            const estado = effectiveState(reservation, now);
            const own = reservation.usuarioId === userId;
            const remaining = secondsUntil(reservation.expiraEn, now);
            return (
              <article className={`sale-card reservation-card ${estado}`} key={reservation._id}>
                <div className="sale-heading">
                  <div>
                    <span>Reserva {reservation._id}</span>
                    <h3>{reservation.eventoNombre || "Evento no disponible"}</h3>
                  </div>
                  <span className={`status reservation-status ${estado}`}>{reservationStateLabel(estado)}</span>
                </div>
                {reservation.fechaHora && (
                  <p>{formatDate(reservation.fechaHora)}{reservation.ciudad ? ` · ${reservation.ciudad}` : ""}</p>
                )}
                <p>Función: {reservation.funcionId}</p>
                {scope === "todas" && <p>Usuario: {reservation.usuarioId}</p>}
                <div className="sale-items">
                  {(reservation.items || []).map((item, index) => (
                    <span key={`${item.seccion}-${item.silla || index}`}>
                      {item.seccion}{item.silla ? ` · ${item.silla}` : ` · ${item.cantidad || 0} cupo(s)`}
                    </span>
                  ))}
                </div>
                <p className="reservation-dates">
                  Creada: {formatDate(reservation.creadaEn)}
                  {estado !== "activa" && reservation.expiraEn && <><br />Plazo hasta: {formatDate(reservation.expiraEn)}</>}
                </p>
                {estado === "activa" && (
                  <p className="reservation-countdown">Vence en <strong>{formatCountdown(remaining)}</strong></p>
                )}
                <div className="sale-totals">
                  <span>{(reservation.items || []).length} ítem(s)</span>
                  <strong>{formatMoney(reservationTotal(reservation, reservation.precios))}</strong>
                </div>
                {estado === "activa" && own && (
                  <div className="reservation-buttons">
                    <button type="button" className="primary" onClick={() => onResume?.(reservation)}>Continuar compra</button>
                    <button type="button" className="secondary" onClick={() => cancel(reservation)}>Cancelar</button>
                  </div>
                )}
                {estado === "pagada" && own && (
                  <div className="reservation-buttons">
                    <button type="button" className="secondary" onClick={() => onGoTickets?.()}>Ver mis boletas</button>
                  </div>
                )}
              </article>
            );
          })}
          {!visible.length && (
            <p className="empty">
              {reservations.length ? "No hay reservas con este estado." : "No hay reservas registradas."}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
