import * as React from "react";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "./services/api";
import AdminPanel from "./components/AdminPanel";
import ReservationsPanel from "./components/ReservationsPanel";
import SeatMap from "./components/SeatMap/SeatMap";
import { cartSummary, formatMoney, parseSeatLabel, secondsUntil } from "./utils/cart";
import { latestActiveReservation, reservationItemsToCart } from "./utils/reservations";
import { dedupePublishedEvents, REPORT_LABELS, resolveSaleEvent } from "./utils/ui";
import {
  defaultReportPreferences,
  moveVisibleReport,
  parseReportPreferences,
  REPORT_PREFERENCES_KEY,
} from "./utils/reportPreferences";
import {
  attendanceReportSections,
  flattenReportRows,
  reportColumns,
} from "./utils/reportTable";

const REPORTS = REPORT_LABELS;
const REPORT_GROUPS = [
  ["Operación", ["occupancy", "inventory-value", "show-availability", "low-sales"]],
  ["Ventas y finanzas", ["sales", "sales-by-type", "organizers", "revenue", "refunds"]],
  ["Clientes y acceso", ["buyers-by-age", "top-seats", "fraud-attempts", "attendance"]],
];

const LABELS = {
  funcionId: "Función",
  seccion: "Sección",
  vendidas: "Boletas vendidas",
  reservadas: "Reservadas",
  bloqueadas: "Bloqueadas",
  disponibles: "Disponibles",
  ocupadas: "Ocupadas",
  ventas: "Ventas",
  ingresos: "Ingresos",
  boletas: "Boletas",
  ordenes: "Órdenes",
  compradores: "Compradores",
  asistentes: "Asistentes",
  inasistentes: "Inasistentes",
  evento: "Evento",
  eventoId: "ID del evento",
  puerta: "Puerta",
  franjaHoraria: "Hora",
  resultado: "Resultado",
  intentos: "Intentos",
  cantidad: "Cantidad",
  monto: "Monto",
  ventasBrutas: "Ventas brutas",
  reembolsos: "Devoluciones",
  ingresoNeto: "Ingreso neto",
  rango: "Rango de edad",
  nombre: "Nombre",
  ciudad: "Ciudad",
  fecha: "Fecha",
  fechaHora: "Fecha",
  capacidad: "Capacidad",
  boletasVendidas: "Boletas vendidas",
  categoria: "Categoría",
  organizador: "Organizador",
  organizadorId: "ID del organizador",
  nit: "NIT",
  comision: "Comisión",
  estado: "Estado",
  eventos: "Eventos",
  porEdad: "Desglose por edad",
  secciones: "Secciones",
  id: "Identificador",
  nombreEvento: "Evento",
  recinto: "Recinto",
  silla: "Silla / mesa",
  valorInventario: "Valor disponible",
  ocupacionPorcentaje: "Ocupación",
  tipo: "Tipo",
};

function formatReportValue(key, value) {
  if (value == null) return "-";
  if (["ocupacionPorcentaje", "comision"].includes(key)) {
    return `${new Intl.NumberFormat("es-CO", { maximumFractionDigits: 2 }).format(value)}%`;
  }
  if (typeof value === "object") return Array.isArray(value) ? value.join(", ") : "-";
  if (["ingresos", "monto", "ventasBrutas", "reembolsos", "ingresoNeto", "precio", "valorInventario"].includes(key)) {
    return new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 }).format(value);
  }
  if (key === "fechaHora") {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString("es-CO");
  }
  return String(value);
}

function ReportCell({ column, value }) {
  if (Array.isArray(value) && value.some((item) => item && typeof item === "object")) {
    const summary = column === "porEdad"
      ? `Ver desglose por edad (${value.length})`
      : `${value.length} ${LABELS[column]?.toLowerCase() || "elementos"}`;
    return (
      <details className="report-cell-details">
        <summary>{summary}</summary>
        <ul>
          {value.map((item, index) => (
            <li key={index}>
              {item && typeof item === "object"
                ? Object.entries(item)
                  .filter(([, itemValue]) => itemValue != null)
                  .map(([key, itemValue]) => `${LABELS[key] || key}: ${formatReportValue(key, itemValue)}`)
                  .join(" · ")
                : formatReportValue(column, item)}
            </li>
          ))}
        </ul>
      </details>
    );
  }
  return formatReportValue(column, value);
}

function formatTicketDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString("es-CO", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function cartItemDetails(item) {
  const label = item.silla ? parseSeatLabel(item.silla, item.seccion) : null;
  return (
    <div>
      <strong>{item.etiqueta || item.silla}</strong>
      {label && (label.mesa !== "-"
        ? <small>Sección {label.seccion} · mesa {label.mesa}</small>
        : <small>Sección {label.seccion} · fila {label.fila} · silla {label.numero}</small>)}
      {!item.silla && <small>{item.cantidad} cupo(s) · {formatMoney(item.precioUnitario)} c/u</small>}
      {item.silla && <small>{formatMoney(item.precioUnitario)} c/u</small>}
    </div>
  );
}

function userIdFromToken(token) {
  if (!token) return null;
  try {
    const payload = token.split(".")[1];
    const normalized = payload.replace(/-/g, "+").replace(/_/g, "/");
    const decoded = JSON.parse(atob(normalized));
    return decoded.sub || null;
  } catch {
    return null;
  }
}

function ReportRows({ reportName, rows }) {
  if (!rows.length) {
    return <p className="empty">No hay resultados para mostrar.</p>;
  }

  const flat = flattenReportRows(reportName, rows);
  const columns = reportColumns(reportName, flat);
  const shortLabels = reportName === "occupancy"
    ? { vendidas: "Vendidas", reservadas: "Reservadas", disponibles: "Libres" }
    : reportName === "inventory-value"
      ? { precio: "Precio/u", vendidas: "Vendidas", reservadas: "Reservadas", disponibles: "Libres", valorInventario: "Valor disp." }
      : {};

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>{columns.map((column) => (
            <th scope="col" key={column}>{shortLabels[column] || LABELS[column] || column}</th>
          ))}</tr>
        </thead>
        <tbody>
          {flat.slice(0, 20).map((row, index) => (
            <tr key={index}>{columns.map((column) => (
              <td key={column}><ReportCell column={column} value={row[column]} /></td>
            ))}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ReportTable({ reportName, report }) {
  const data = report.data;
  if (reportName === "attendance") {
    return (
      <div className="report-facets">
        {attendanceReportSections(data).map(({ key, label, rows }) => (
          <section key={key}>
            <h4>{label}</h4>
            <ReportRows reportName={key === "porFuncion" ? "attendance-functions" : "attendance-gates"} rows={rows} />
          </section>
        ))}
      </div>
    );
  }
  if (!Array.isArray(data)) {
    return (
      <dl className="report-summary">
        {Object.entries(data || {}).map(([key, value]) => (
          <div key={key}><dt>{LABELS[key] || key}</dt><dd><ReportCell column={key} value={value} /></dd></div>
        ))}
      </dl>
    );
  }
  return <ReportRows reportName={reportName} rows={data} />;
}

export default function App() {
  const [tab, setTab] = useState("eventos");
  const [events, setEvents] = useState([]);
  const [selectedShow, setSelectedShow] = useState("");
  const [availability, setAvailability] = useState(null);
  const [availabilityLoading, setAvailabilityLoading] = useState(false);
  const [cart, setCart] = useState([]);
  const [reservation, setReservation] = useState(null);
  const [remaining, setRemaining] = useState(0);
  const expirationCheckStarted = useRef(false);
  const [tickets, setTickets] = useState([]);
  const [sales, setSales] = useState([]);
  const [salesLoading, setSalesLoading] = useState(false);
  const [reports, setReports] = useState({});
  const [reportFilters, setReportFilters] = useState({});
  const [activeReport, setActiveReport] = useState("");
  const [selectedReport, setSelectedReport] = useState("");
  const [reportPreferences, setReportPreferences] = useState(() => parseReportPreferences(
    localStorage.getItem(REPORT_PREFERENCES_KEY),
    REPORTS.map(([name]) => name),
  ));
  const [message, setMessage] = useState("");
  const [login, setLogin] = useState({ correo: "", contrasena: "" });
  const [register, setRegister] = useState({
    nombre: "",
    correo: "",
    contrasena: "",
    fechaNacimiento: "",
    rol: "comprador",
  });
  const [authMode, setAuthMode] = useState("login");
  const [token, setToken] = useState(() => localStorage.getItem("ticketflow_token"));
  const [role, setRole] = useState(() => localStorage.getItem("ticketflow_role"));
  const [userId, setUserId] = useState(() => {
    const stored = localStorage.getItem("ticketflow_userId");
    if (stored) return stored;
    return userIdFromToken(localStorage.getItem("ticketflow_token"));
  });
  const [authLoading, setAuthLoading] = useState(false);
  const availabilityRequest = useRef(0);

  useEffect(() => {
    localStorage.setItem(REPORT_PREFERENCES_KEY, JSON.stringify(reportPreferences));
  }, [reportPreferences]);

  useEffect(() => {
    api.publicEvents()
        .then(({ data }) => {
          setEvents(dedupePublishedEvents(data));
        })
      .catch((error) => setMessage(error.message));
  }, []);

  useEffect(() => {
    if (!reservation?.expiraEn) return;
    expirationCheckStarted.current = false;
    const update = () => {
      const seconds = secondsUntil(reservation.expiraEn);
      setRemaining(seconds);
      if (seconds === 0 && !expirationCheckStarted.current) {
        expirationCheckStarted.current = true;
        api.getReservation(reservation._id)
          .then(({ data }) => {
            if (data.estado !== "activa" || secondsUntil(data.expiraEn) === 0) {
              setReservation(null);
              setCart([]);
              setRemaining(0);
              setMessage("La reserva venció y las entradas fueron liberadas.");
              chooseShow(selectedShow);
            } else {
              setReservation(data);
            }
          })
          .catch((error) => {
            setReservation(null);
            setCart([]);
            setRemaining(0);
            setMessage(requestError(error));
            chooseShow(selectedShow);
          });
      }
    };
    update();
    const timer = window.setInterval(update, 1000);
    return () => window.clearInterval(timer);
  }, [reservation]);

  const shows = useMemo(
    () =>
      events.flatMap((event) =>
        (event.funciones || []).map((show) => ({
          ...show,
          eventoNombre: event.nombre,
          eventoId: event._id,
        })),
      ),
    [events],
  );

  const selectedShowData = useMemo(
    () => shows.find((show) => show.funcionId === selectedShow) || null,
    [shows, selectedShow],
  );

  const selectedSeatIds = useMemo(
    () => cart.filter((item) => item.silla).map((item) => item.silla),
    [cart],
  );

  const generalQuantities = useMemo(
    () => Object.fromEntries(cart.filter((item) => !item.silla).map((item) => [item.seccion, item.cantidad])),
    [cart],
  );

  async function chooseShow(showId) {
    const requestId = ++availabilityRequest.current;
    setSelectedShow(showId);
    setCart([]);
    setReservation(null);
    setRemaining(0);
    setAvailability(null);
    setAvailabilityLoading(true);
    setMessage("Cargando la distribución de esta función...");
    try {
      const { data } = await api.availability(showId);
      if (requestId !== availabilityRequest.current) return;
      setAvailability(data);
      setAvailabilityLoading(false);
      setMessage("");
    } catch (error) {
      if (requestId !== availabilityRequest.current) return;
      setAvailability(null);
      setAvailabilityLoading(false);
      setMessage(requestError(error));
      if (error.status === 401) setTab("boletas");
    }
  }

  async function refreshAvailability({ silent = false } = {}) {
    const showId = selectedShow;
    if (!showId) return;
    const requestId = ++availabilityRequest.current;
    if (!silent) setAvailabilityLoading(true);
    try {
      const { data } = await api.availability(showId);
      if (requestId !== availabilityRequest.current) return;
      setAvailability(data);
      if (!reservation) {
        // Quita del carrito lo que otra persona haya tomado mientras tanto.
        const free = new Set(
          (data.secciones || []).flatMap((section) =>
            (section.sillas || []).filter((seat) => seat.estado === "libre").map((seat) => seat.silla)),
        );
        const generalAvailable = new Map(
          (data.secciones || []).filter((section) => !section.sillas).map((section) => [section.seccion, section.disponibles]),
        );
        setCart((current) => current
          .filter((item) => !item.silla || free.has(item.silla))
          .map((item) => (item.silla || !generalAvailable.has(item.seccion)
            ? item
            : { ...item, cantidad: Math.min(item.cantidad, generalAvailable.get(item.seccion)) }))
          .filter((item) => item.silla || item.cantidad > 0));
      }
    } catch (error) {
      if (requestId !== availabilityRequest.current) return;
      setMessage(requestError(error));
    } finally {
      if (requestId === availabilityRequest.current) setAvailabilityLoading(false);
    }
  }

  function addGeneralTicket(section) {
    const zone = availability?.secciones?.find((item) => item.seccion === section);
    const current = cart.find((item) => item.seccion === section && !item.silla)?.cantidad || 0;
    if (!zone || current >= zone.disponibles) return;
    setGeneralQuantity(section, current + 1);
  }

  function toggleSeat(section, seat) {
    if (seat.estado !== "libre") return;
    const unitPrice = Number(selectedShowData?.precios?.[section] || 0);
    setCart((current) =>
      current.some((item) => item.silla === seat.silla)
        ? current.filter((item) => item.silla !== seat.silla)
        : [...current, {
          seccion: section,
          silla: seat.silla,
          cantidad: 1,
          precioUnitario: unitPrice,
          etiqueta: seat.silla,
        }],
    );
  }

  function setGeneralQuantity(section, quantity) {
    const amount = Math.max(0, Number(quantity || 0));
    const unitPrice = Number(selectedShowData?.precios?.[section] || 0);
    setCart((current) => {
      const others = current.filter((item) => item.seccion !== section || item.silla);
      if (amount === 0) return others;
      return [
        ...others,
        {
          seccion: section,
          silla: null,
          cantidad: amount,
          precioUnitario: unitPrice,
          etiqueta: `Zona ${section}`,
        },
      ];
    });
  }

  async function reserve() {
    if (!selectedShow || !cart.length) {
      setMessage("Selecciona al menos una silla disponible.");
      return;
    }
    if (!token) {
      setTab("boletas");
      setMessage("Inicia sesión antes de crear una reserva.");
      return;
    }
    try {
      const reservationItems = cart.map((item) => ({
        seccion: item.seccion,
        silla: item.silla,
        cantidad: item.silla ? 1 : item.cantidad,
      }));
      const { data } = await api.reserve(selectedShow, reservationItems);
      setReservation(data);
      setMessage("Reserva creada durante 10 minutos.");
      refreshAvailability({ silent: true });
    } catch (error) {
      setMessage(requestError(error));
      if (error.status === 401) setTab("boletas");
    }
  }

  async function cancelReservation() {
    if (!reservation) return;
    try {
      await api.cancelReservation(reservation._id);
      setReservation(null);
      setCart([]);
      await chooseShow(selectedShow);
      setMessage("Reserva cancelada.");
    } catch (error) {
      setMessage(requestError(error));
    }
  }

  /** Retoma una reserva activa: carga su función, el mapa y el carrito con sus ítems. */
  async function resumeReservation(target, { switchTab = true } = {}) {
    if (!target) return;
    if (switchTab) setTab("eventos");
    await chooseShow(target.funcionId);
    setReservation(target);
    setCart(reservationItemsToCart(target, target.precios || {}));
    setMessage(`Retomaste la reserva ${target._id}. Completa el pago antes de que venza.`);
  }

  async function pay() {
    if (!reservation) return;
    const key = `front-${crypto.randomUUID()}`;
    try {
      await api.pay(reservation._id, key);
      setReservation(null);
      setCart([]);
      setMessage("Pago simulado completado.");
      refreshAvailability({ silent: true });
      await loadTickets();
    } catch (error) {
      setMessage(requestError(error));
    }
  }

  async function signIn(event) {
    event.preventDefault();
    setAuthLoading(true);
    try {
      const { data } = await api.login(login.correo, login.contrasena);
      localStorage.setItem("ticketflow_token", data.access_token);
      localStorage.setItem("ticketflow_role", data.usuario?.rol || "");
      localStorage.setItem("ticketflow_userId", data.usuario?._id || "");
      setToken(data.access_token);
      setRole(data.usuario?.rol || "");
      setUserId(data.usuario?._id || "");
      setMessage(`Sesión iniciada como ${data.usuario?.correo || login.correo}`);
      setTab("eventos");
    } catch (error) {
      setMessage(requestError(error));
    } finally {
      setAuthLoading(false);
    }
  }

  async function signUp(event) {
    event.preventDefault();
    try {
      await api.register(register);
      setLogin({ correo: register.correo, contrasena: register.contrasena });
      setAuthMode("login");
      setMessage("Cuenta creada. Ahora inicia sesión.");
    } catch (error) {
      setMessage(requestError(error));
    }
  }

  async function loadTickets() {
    try {
      const { data } = await api.mineTickets();
      setTickets(data);
    } catch (error) {
      setMessage(requestError(error));
    }
  }

  async function loadSales() {
    if (!userId) return;
    setSalesLoading(true);
    try {
      const [ordersResult, eventsResult] = await Promise.all([
        api.getUserOrders(userId),
        api.allEvents(),
      ]);
      const allEvents = Array.isArray(eventsResult.data) ? eventsResult.data : [];
      const venueCache = new Map();
      const resolved = await Promise.all((Array.isArray(ordersResult.data) ? ordersResult.data : []).map(async (order) => {
        const eventInfo = resolveSaleEvent(order, allEvents);
        let venueName = "";
        const venueId = eventInfo?.show?.recintoId;
        if (venueId) {
          if (!venueCache.has(venueId)) {
            try {
              venueCache.set(venueId, (await api.venues.get(venueId)).data);
            } catch {
              venueCache.set(venueId, null);
            }
          }
          venueName = venueCache.get(venueId)?.nombre || "";
        }
        const ticketsCount = (order.items || []).reduce(
          (sum, item) => sum + (item.silla ? 1 : Number(item.cantidad || 0)),
          0,
        );
        return {
          ...order,
          eventoNombre: eventInfo?.event?.nombre || "Evento no disponible",
          funcionId: order.funcionId,
          fechaHora: eventInfo?.show?.fechaHora || null,
          recintoNombre: venueName,
          ciudad: eventInfo?.show?.ciudad || "",
          ticketsCount,
        };
      }));
      setSales(resolved);
    } catch (error) {
      setMessage(requestError(error));
      setSales([]);
    } finally {
      setSalesLoading(false);
    }
  }

  async function loadReport(name) {
    if (!name) return;
    setActiveReport(name);
    if (!token) {
      setAuthMode("login");
      setTab("boletas");
      setMessage("Inicia sesión antes de consultar reportes.");
      return;
    }
    if (!["administrador", "organizador"].includes(role)) {
      setMessage("Tu rol no tiene permiso para consultar reportes.");
      return;
    }
    try {
      const { data, response } = await api.report(name, reportFilters);
      setReports((current) => ({
        ...current,
        [name]: { data, cache: response.headers.get("X-Cache") },
      }));
      setReportPreferences((current) => ({
        ...current,
        hidden: current.hidden.filter((item) => item !== name),
      }));
    } catch (error) {
      setMessage(requestError(error));
      if (error.status === 401) setTab("boletas");
    }
  }

  useEffect(() => {
    if (tab === "boletas" && token) loadTickets();
  }, [tab, token]);

  // Al recargar la página o iniciar sesión se recupera la reserva activa vigente,
  // para que el temporizador y el carrito no se pierdan.
  useEffect(() => {
    if (!token || reservation) return;
    let cancelled = false;
    api.listReservations({ estado: "activa" })
      .then(({ data }) => {
        const active = latestActiveReservation(Array.isArray(data) ? data : []);
        if (!cancelled && active) resumeReservation(active, { switchTab: false });
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [token]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (tab === "ventas" && token && userId) loadSales();
  }, [tab, token, userId]);

  function logout() {
    localStorage.removeItem("ticketflow_token");
    localStorage.removeItem("ticketflow_role");
    localStorage.removeItem("ticketflow_userId");
    setToken(null);
    setRole(null);
    setUserId(null);
    setTickets([]);
    setSales([]);
    setReports({});
    setMessage("Sesión cerrada.");
  }

  function hideReport(name) {
    setReportPreferences((current) => ({
      ...current,
      hidden: [...new Set([...current.hidden, name])],
    }));
  }

  function showReport(name) {
    setReportPreferences((current) => ({
      ...current,
      hidden: current.hidden.filter((item) => item !== name),
    }));
  }

  function requestError(error) {
    if (error.status === 401) {
      localStorage.removeItem("ticketflow_token");
      localStorage.removeItem("ticketflow_role");
      localStorage.removeItem("ticketflow_userId");
      setToken(null);
      setRole(null);
      setUserId(null);
      return "Tu sesión expiró o no has iniciado sesión.";
    }
    if (error.status === 403) {
      return "No tienes permiso para realizar esta acción.";
    }
    return error.message;
  }

  const timer = `${String(Math.floor(remaining / 60)).padStart(2, "0")}:${String(remaining % 60).padStart(2, "0")}`;
  const cartTotals = cartSummary(cart);

  return (
    <main className="app">
      <header>
        <div>
          <strong>TicketFlow</strong>
          <span>Compra y administración de eventos</span>
        </div>
        <nav aria-label="Navegación principal">
          {[
            ["eventos", "Eventos"],
            ["boletas", "Mis boletas"],
            ...(token ? [["reservas", "Reservas"]] : []),
            ...(token ? [["ventas", "Mis compras"]] : []),
            ["reportes", "Reportes"],
            ...(token ? [["administracion", "Administración"]] : []),
          ].map(([id, label]) => (
            <button className={tab === id ? "active" : ""} key={id} onClick={() => setTab(id)}>
              {label}
            </button>
          ))}
          {token && <button className="logout-button" onClick={logout}>Cerrar sesión</button>}
        </nav>
      </header>

      {message && <div className="notice" role="status">{message}</div>}

      {tab === "eventos" && (
        <section className="grid">
          <aside className="panel">
            <h2>Eventos publicados</h2>
            {events.map((event) => (
              <article className="event-card" key={event._id}>
                <strong>{event.nombre}</strong>
                {event.atributos?.descripcion && <p>{event.atributos.descripcion}</p>}
                {(event.funciones || []).map((show) => (
                  <button
                    className={`show ${selectedShow === show.funcionId ? "active" : ""}`}
                    key={show.funcionId}
                    onClick={() => chooseShow(show.funcionId)}
                  >
                    <strong>{show.ciudad}</strong>
                    <small>{formatTicketDate(show.fechaHora)}</small>
                  </button>
                ))}
              </article>
            ))}
          </aside>

          <div className="panel map">
            <div className="section-heading">
              <h2>
                Mapa de sillas y zonas
                {selectedShowData && <small className="map-subtitle">{selectedShowData.eventoNombre} · {selectedShowData.ciudad}</small>}
              </h2>
              {availability && (
                <button type="button" className="map-refresh" onClick={() => refreshAvailability()} disabled={availabilityLoading}>
                  {availabilityLoading ? "Actualizando..." : "Actualizar"}
                </button>
              )}
            </div>
            {!availability ? (
              <p className="empty">{availabilityLoading ? "Cargando disponibilidad..." : "Selecciona una función."}</p>
            ) : (
              <>
                <SeatMap
                  availability={availability}
                  prices={selectedShowData?.precios}
                  selectedIds={selectedSeatIds}
                  generalQuantities={generalQuantities}
                  onSeatClick={toggleSeat}
                  onGeneralClick={addGeneralTicket}
                />
                {availability.secciones.some((section) => !section.sillas) && (
                  <div className="general-zones">
                    <h3>Zonas generales (sin silla asignada)</h3>
                    {availability.secciones.filter((section) => !section.sillas).map((section) => (
                      <div className="general-zone" key={section.seccion}>
                        <p>
                          <strong>{section.seccion}</strong> · {section.disponibles} disponibles
                          {selectedShowData?.precios?.[section.seccion] != null && ` · ${formatMoney(selectedShowData.precios[section.seccion])} c/u`}
                        </p>
                        <label>
                          Cantidad
                          <input
                            type="number"
                            min="0"
                            max={section.disponibles}
                            disabled={selectedShowData?.precios?.[section.seccion] == null}
                            value={generalQuantities[section.seccion] || 0}
                            onChange={(event) => setGeneralQuantity(
                              section.seccion,
                              Math.min(Number(event.target.value || 0), section.disponibles),
                            )}
                          />
                        </label>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>

          <aside className="panel cart">
            <h2>Carrito</h2>
            {reservation ? (
              <>
                <div className="timer" aria-live="polite">{timer}</div>
                <p className="reservation-meta">
                  Reserva {reservation._id}
                  <span className="status reservation-status activa">Activa</span>
                </p>
                <div className="reserved-items">
                  {cart.map((item) => (
                    <div className="cart-row reserved" key={item.silla || `${item.seccion}-general`}>
                      {cartItemDetails(item)}
                      <div className="cart-line-total">{formatMoney(item.precioUnitario * (item.silla ? 1 : item.cantidad))}</div>
                    </div>
                  ))}
                </div>
                {!!cart.length && (
                  <div className="cart-summary">
                    <span>{cartTotals.quantity} entrada(s) reservada(s)</span>
                    <strong>{formatMoney(cartTotals.subtotal)}</strong>
                  </div>
                )}
                <button onClick={pay} disabled={remaining <= 0}>Confirmar pago simulado</button>
                <button className="secondary" onClick={cancelReservation}>Cancelar reserva</button>
              </>
            ) : (
              <>
                {cart.map((item) => (
                  <div className="cart-row" key={item.silla || `${item.seccion}-general`}>
                    {cartItemDetails(item)}
                    <div className="cart-line-total">{formatMoney(item.precioUnitario * (item.silla ? 1 : item.cantidad))}</div>
                    <button onClick={() => setCart((current) =>
                      item.silla
                        ? current.filter((row) => row.silla !== item.silla)
                        : current.filter((row) => row.seccion !== item.seccion || row.silla)
                    )}>×</button>
                  </div>
                ))}
                {!cart.length && <p className="empty">El carrito está vacío.</p>}
                {!!cart.length && (
                  <div className="cart-summary">
                    <span>{cartTotals.quantity} entrada(s)</span>
                    <strong>{formatMoney(cartTotals.subtotal)}</strong>
                  </div>
                )}
                <button disabled={!cart.length} onClick={reserve}>Reservar</button>
              </>
            )}
          </aside>
        </section>
      )}

      {tab === "boletas" && (
        <section className="panel">
          <div className="section-heading">
            <h2>Mis boletas</h2>
            {token && <button className="logout" onClick={logout}>Cerrar sesión</button>}
          </div>
          {!token ? (
            <div className="auth-panel">
              <div className="auth-tabs">
                {authMode === "login" ? (
                  <button type="button" onClick={() => setAuthMode("register")}>Crear cuenta</button>
                ) : (
                  <button type="button" onClick={() => setAuthMode("login")}>Iniciar sesión</button>
                )}
              </div>
              {authMode === "login" ? (
                <form className="login" onSubmit={signIn}>
                  <label>Correo electrónico<input type="email" required value={login.correo} onChange={(event) => setLogin({ ...login, correo: event.target.value })} /></label>
                  <label>Contraseña<input type="password" required value={login.contrasena} onChange={(event) => setLogin({ ...login, contrasena: event.target.value })} /></label>
                  <button disabled={authLoading}>{authLoading ? "Iniciando sesión..." : "Iniciar sesión"}</button>
                </form>
              ) : (
                <form className="login" onSubmit={signUp}>
                  <label>Nombre completo<input required value={register.nombre} onChange={(e) => setRegister({ ...register, nombre: e.target.value })} /></label>
                  <label>Correo electrónico<input required type="email" value={register.correo} onChange={(e) => setRegister({ ...register, correo: e.target.value })} /></label>
                  <label>Contraseña (mínimo 6 caracteres)<input required minLength="6" type="password" value={register.contrasena} onChange={(e) => setRegister({ ...register, contrasena: e.target.value })} /></label>
                  <label>Fecha de nacimiento<input required type="date" value={register.fechaNacimiento} onChange={(e) => setRegister({ ...register, fechaNacimiento: e.target.value })} /></label>
                  <label>Tipo de cuenta
                    <select value={register.rol} onChange={(e) => setRegister({ ...register, rol: e.target.value })}>
                      <option value="comprador">Comprador</option>
                      <option value="validador">Validador</option>
                    </select>
                  </label>
                  <button>Crear cuenta</button>
                </form>
              )}
            </div>
          ) : (
            <>
              <button onClick={loadTickets}>Actualizar boletas</button>
              <div className="tickets">
                {tickets.map((ticket) => (
                  <article key={ticket._id}>
                    {ticket.qr?.startsWith("data:image") && (
                      <img className="ticket-qr" src={ticket.qr} alt={`Código QR de la boleta ${ticket._id}`} />
                    )}
                    <h3>{ticket._id}</h3>
                    {ticket.eventoDisponible ? (
                      <>
                        <p className="ticket-event">{ticket.eventoNombre}</p>
                        {ticket.eventoFechaHora && (
                          <p>{formatTicketDate(ticket.eventoFechaHora)}</p>
                        )}
                        {ticket.recintoNombre && (
                          <p>{ticket.recintoNombre}{ticket.recintoCiudad ? ` · ${ticket.recintoCiudad}` : ""}</p>
                        )}
                      </>
                    ) : (
                      <p className="ticket-event unavailable">Información del evento no disponible</p>
                    )}
                    {ticket.qr && !ticket.qr.startsWith("data:image") && (
                      <code className="ticket-code">{ticket.codigo || ticket.qr}</code>
                    )}
                    <p>
                      <strong>{ticket.seccion}</strong>
                      {ticket.silla
                        ? ` · ${ticket.silla}`
                        : ` · ${ticket.cantidad} cupo(s)`}
                    </p>
                    <p>Precio: {formatMoney(ticket.precio)}</p>
                    <span className={`status ${ticket.estado}`}>{ticket.estado}</span>
                  </article>
                ))}
                {!tickets.length && <p className="empty">No hay boletas disponibles.</p>}
              </div>
            </>
          )}
        </section>
      )}

      {tab === "reservas" && token && (
        <ReservationsPanel
          role={role}
          userId={userId}
          onResume={resumeReservation}
          onGoTickets={() => setTab("boletas")}
          onMessage={setMessage}
          onRequestError={requestError}
        />
      )}

      {tab === "ventas" && (
        <section className="panel">
          <div className="section-heading">
            <h2>Mis compras</h2>
            <button type="button" onClick={loadSales}>Actualizar compras</button>
          </div>
          {salesLoading ? (
            <p className="empty">Cargando compras...</p>
          ) : (
            <div className="sales-grid">
              {sales.map((sale) => (
                <article className="sale-card" key={sale._id}>
                  <div className="sale-heading">
                    <div>
                      <span>Compra {sale._id}</span>
                      <h3>{sale.eventoNombre}</h3>
                    </div>
                    <span className={`status ${sale.estado}`}>{sale.estado}</span>
                  </div>
                  {sale.fechaHora && <p>{formatTicketDate(sale.fechaHora)}</p>}
                  {sale.recintoNombre && (
                    <p>{sale.recintoNombre}{sale.ciudad ? ` · ${sale.ciudad}` : ""}</p>
                  )}
                  <p>Función: {sale.funcionId}</p>
                  <div className="sale-items">
                    {(sale.items || []).map((item, index) => (
                      <span key={`${item.seccion}-${item.silla || index}`}>
                        {item.seccion}
                        {item.silla ? ` · ${item.silla}` : ` · ${item.cantidad || 0} cupo(s)`}
                      </span>
                    ))}
                  </div>
                  <div className="sale-totals">
                    <span>{sale.ticketsCount} boleta(s)</span>
                    <strong>{formatMoney(sale.subtotal)}</strong>
                  </div>
                </article>
              ))}
              {!sales.length && <p className="empty">No hay compras registradas.</p>}
            </div>
          )}
        </section>
      )}

      {tab === "reportes" && (
        <section className="panel">
          <h2>Panel de reportes</h2>
          {!token || !["administrador", "organizador"].includes(role) ? (
            <div className="login-required">
              <h3>{token ? "Tu rol no puede consultar reportes" : "Necesitas iniciar sesión"}</h3>
              <p>Los reportes están disponibles para cuentas administradoras y organizadoras.</p>
              {!token && (
                <button
                  type="button"
                  className="primary"
                  onClick={() => {
                    setAuthMode("login");
                    setTab("boletas");
                  }}
                >
                  Ir a iniciar sesión
                </button>
              )}
            </div>
          ) : (
            <>
              <div className="report-picker">
                <label htmlFor="report-choice">Elegir reporte</label>
                <div>
                  <select id="report-choice" value={selectedReport} onChange={(event) => setSelectedReport(event.target.value)}>
                    <option value="">Selecciona un reporte...</option>
                    {REPORT_GROUPS.map(([group, names]) => (
                      <optgroup label={group} key={group}>
                        {names.map((name) => {
                          const label = REPORTS.find(([id]) => id === name)?.[1];
                          return <option value={name} key={name}>{label}</option>;
                        })}
                      </optgroup>
                    ))}
                  </select>
                  <button type="button" className="primary" disabled={!selectedReport} onClick={() => loadReport(selectedReport)}>
                    Consultar reporte
                  </button>
                </div>
              </div>
              {["occupancy", "inventory-value", "sales", "show-availability", "buyers-by-age", "top-seats", "low-sales", "refunds", "attendance"].includes(activeReport) && (
                <div className="report-filters">
                  {["occupancy", "inventory-value", "show-availability", "sales", "buyers-by-age", "attendance"].includes(activeReport) && (
                    <label>
                      {["show-availability", "sales", "buyers-by-age"].includes(activeReport)
                        ? "ID de evento o función"
                        : "ID de función"}
                      <input
                        value={reportFilters.funcion_id || reportFilters.evento_id || ""}
                        onChange={(event) => setReportFilters((current) => ({
                          ...current,
                          ...(activeReport === "show-availability" || activeReport === "sales" || activeReport === "buyers-by-age"
                            ? { evento_id: event.target.value }
                            : { funcion_id: event.target.value }),
                        }))}
                        placeholder={["show-availability", "sales", "buyers-by-age"].includes(activeReport)
                          ? "Ej. evt_rock_01"
                          : "Ej. fn_rock_01"}
                      />
                    </label>
                  )}
                  {activeReport === "occupancy" && (
                    <label>
                      Sección
                      <input value={reportFilters.seccion || ""} onChange={(event) => setReportFilters((current) => ({ ...current, seccion: event.target.value }))} placeholder="Ej. NORTE" />
                    </label>
                  )}
                  {["sales", "buyers-by-age", "refunds"].includes(activeReport) && (
                    <>
                      <label>
                        Desde
                        <input type="datetime-local" value={reportFilters.desde || ""} onChange={(event) => setReportFilters((current) => ({ ...current, desde: event.target.value }))} />
                      </label>
                      <label>
                        Hasta
                        <input type="datetime-local" value={reportFilters.hasta || ""} onChange={(event) => setReportFilters((current) => ({ ...current, hasta: event.target.value }))} />
                      </label>
                    </>
                  )}
                  {activeReport === "top-seats" && (
                    <label>
                      Límite
                      <input type="number" min="1" max="100" value={reportFilters.limite || 10} onChange={(event) => setReportFilters((current) => ({ ...current, limite: event.target.value }))} />
                    </label>
                  )}
                  {activeReport === "low-sales" && (
                    <label>
                      Próximos días
                      <input type="number" min="1" max="365" value={reportFilters.dias || 15} onChange={(event) => setReportFilters((current) => ({ ...current, dias: event.target.value }))} />
                    </label>
                  )}
                  <button type="button" className="primary" onClick={() => loadReport(activeReport)}>Aplicar filtros</button>
                </div>
              )}
            </>
          )}
          {Object.keys(reports).length > 0 && (
            <>
              <div className="report-board-heading">
                <div>
                  <h3>Informes consultados</h3>
                  <p>Ordena, oculta o restaura las tarjetas de este tablero.</p>
                </div>
                <div className="report-board-actions">
                  <details className="hidden-reports">
                    <summary>Ocultos ({reportPreferences.hidden.filter((name) => reports[name]).length})</summary>
                    <div>
                      {reportPreferences.hidden.filter((name) => reports[name]).map((name) => (
                        <button type="button" key={name} onClick={() => showReport(name)}>
                          Mostrar {REPORTS.find(([id]) => id === name)?.[1]}
                        </button>
                      ))}
                      {!reportPreferences.hidden.some((name) => reports[name]) && <span>No hay informes ocultos.</span>}
                    </div>
                  </details>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => setReportPreferences(defaultReportPreferences(REPORTS.map(([name]) => name)))}
                  >
                    Restablecer tablero
                  </button>
                </div>
              </div>
              <div className="reports">
                {reportPreferences.order
                  .filter((name) => reports[name] && !reportPreferences.hidden.includes(name))
                  .map((name, index, visibleNames) => {
                    const report = reports[name];
                    const label = REPORTS.find(([id]) => id === name)?.[1];
                    return (
                      <article key={name}>
                        <div className="report-card-heading">
                          <h3>{label}</h3>
                          <div className="report-card-actions">
                            <button
                              type="button"
                              aria-label={`Mover ${label} antes`}
                              title="Mover antes"
                              disabled={index === 0}
                              onClick={() => setReportPreferences((current) => ({
                                ...current,
                                order: moveVisibleReport(current.order, visibleNames, name, -1),
                              }))}
                            >↑</button>
                            <button
                              type="button"
                              aria-label={`Mover ${label} después`}
                              title="Mover después"
                              disabled={index === visibleNames.length - 1}
                              onClick={() => setReportPreferences((current) => ({
                                ...current,
                                order: moveVisibleReport(current.order, visibleNames, name, 1),
                              }))}
                            >↓</button>
                            <button type="button" aria-label={`Ocultar ${label}`} title="Ocultar informe" onClick={() => hideReport(name)}>×</button>
                          </div>
                        </div>
                        <span className={`cache-badge ${report.cache === "hit" ? "hit" : ""}`}>
                          {report.cache === "hit" ? "Datos desde caché" : "Consultado en MongoDB"}
                        </span>
                        {name === "top-seats" && (
                          <p className="report-note">Ranking combinado de todas las funciones, agrupado por sección y silla o mesa.</p>
                        )}
                        {["occupancy", "inventory-value"].includes(name) && (
                          <p className="report-note">Cada fila corresponde a una sección de la función.</p>
                        )}
                        <ReportTable reportName={name} report={report} />
                      </article>
                    );
                  })}
                {!reportPreferences.order.some((name) => reports[name] && !reportPreferences.hidden.includes(name)) && (
                  <p className="empty">Todas las tarjetas están ocultas. Restáuralas desde «Ocultos».</p>
                )}
              </div>
            </>
          )}
        </section>
      )}

      {tab === "administracion" && token && (
        <AdminPanel
          role={role}
          onMessage={setMessage}
          onAuthExpired={() => {
            localStorage.removeItem("ticketflow_token");
            localStorage.removeItem("ticketflow_role");
            localStorage.removeItem("ticketflow_userId");
            setToken(null);
            setRole(null);
            setUserId(null);
            setTab("boletas");
            setMessage("La sesión expiró. Inicia sesión nuevamente.");
          }}
        />
      )}
    </main>
  );
}
