import * as React from "react";
import { useEffect, useMemo, useState } from "react";
import { api } from "../services/api";
import ZoneCodeSelect from "./ZoneCodeSelect";
import {
  addRow, addSeatsToRow, addTable, buildNewZone, cleanSections, nextName, normalizeCode, zoneOption, zoneUnits,
} from "../utils/venueEdit";

/*
  Ampliar el escenario de una función ya creada (incluso publicada), usando solo
  endpoints que ya existen en el backend:
   - PATCH /api/v1/venues/{id}  -> más filas, más sillas por fila, más mesas (estructura en MongoDB)
   - POST  /api/v1/batches      -> más cupos en zona general / zona nueva (precio, Redis, lote y factura)
  Nunca se quitan sillas: lo vendido sigue existiendo con el mismo id.
*/

function money(value) {
  return new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 }).format(value || 0);
}

const isCancelled = (estado) => ["cancelado", "cancelada"].includes(estado);

export default function VenueExpansion({ safeCall, onMessage }) {
  const [events, setEvents] = useState([]);
  const [eventId, setEventId] = useState("");
  const [funcionId, setFuncionId] = useState("");
  const [venue, setVenue] = useState(null);
  const [availability, setAvailability] = useState(null);
  const [busy, setBusy] = useState(false);
  const [drafts, setDrafts] = useState({});
  const [zone, setZone] = useState({ codigo: "", tipo: "numerada", precio: 100000, filas: 3, sillasPorFila: 20, mesas: 4, capacidadMesa: 4, capacidad: 200 });

  async function loadEvents() {
    const result = await safeCall(() => api.adminEvents.list());
    if (result) setEvents((result.data || []).filter((item) => !isCancelled(item.estado)));
  }

  useEffect(() => { loadEvents(); }, []);

  const event = events.find((item) => item._id === eventId) || null;
  const shows = (event?.funciones || []).filter((item) => !isCancelled(item.estado));
  const show = shows.find((item) => item.funcionId === funcionId) || null;
  const prices = show?.precios || {};

  const sharedWith = useMemo(() => {
    if (!show) return [];
    return events.flatMap((item) => (item.funciones || [])
      .filter((fn) => fn.recintoId === show.recintoId && fn.funcionId !== show.funcionId && !isCancelled(fn.estado))
      .map((fn) => `${item.nombre} (${fn.ciudad})`));
  }, [events, show]);

  const stats = useMemo(
    () => new Map((availability?.secciones || []).map((item) => [item.seccion, item])),
    [availability],
  );

  async function loadShow(targetShow = show) {
    if (!targetShow) return;
    const [venueResult, availabilityResult] = await Promise.all([
      safeCall(() => api.venues.get(targetShow.recintoId)),
      safeCall(() => api.availability(targetShow.funcionId)),
    ]);
    setVenue(venueResult ? venueResult.data : null);
    setAvailability(availabilityResult ? availabilityResult.data : null);
  }

  useEffect(() => {
    setVenue(null);
    setAvailability(null);
    setDrafts({});
    if (show) loadShow(show);
  }, [funcionId]);

  const draft = (key, fallback) => drafts[key] ?? fallback;
  const setDraft = (key, value) => setDrafts((current) => ({ ...current, [key]: value }));

  function confirmShared(action) {
    const note = sharedWith.length
      ? `\n\nOjo: este recinto también lo usan ${sharedWith.length} función(es) más (${sharedWith.slice(0, 3).join(", ")}${sharedWith.length > 3 ? "…" : ""}). El cambio de estructura aplica a todas.`
      : "";
    return window.confirm(`${action}${note}\n\n¿Continuar?`);
  }

  /* Cambia la estructura del recinto: se relee de MongoDB justo antes para no pisar otros cambios. */
  async function patchVenue(description, transform) {
    if (!show || busy || !confirmShared(description)) return;
    setBusy(true);
    try {
      const fresh = await safeCall(() => api.venues.get(show.recintoId));
      if (!fresh) return;
      let secciones;
      try {
        secciones = transform(cleanSections(fresh.data.secciones));
      } catch (error) {
        onMessage(error.message);
        return;
      }
      const result = await safeCall(() => api.venues.update(show.recintoId, { secciones }));
      if (result) {
        onMessage(`${description} Guardado en la base de datos.`);
        setDrafts({});
      }
      await loadShow();
    } finally {
      setBusy(false);
    }
  }

  async function createBatch(description, payload) {
    if (!show || busy || !confirmShared(description)) return null;
    setBusy(true);
    try {
      const result = await safeCall(() => api.batches.create({ funcionId: show.funcionId, ...payload }));
      return result;
    } finally {
      setBusy(false);
    }
  }

  async function expandGeneral(section) {
    const cantidad = Number(draft(`gen-${section.codigo}`, 50));
    const precio = Number(draft(`price-${section.codigo}`, prices[section.codigo] ?? 50000));
    if (!Number.isInteger(cantidad) || cantidad < 1 || !(precio > 0)) {
      onMessage("Indica una cantidad (mínimo 1) y un precio mayor a 0.");
      return;
    }
    const result = await createBatch(
      `Se agregarán ${cantidad} cupos a la zona general ${section.codigo} a ${money(precio)} c/u (se genera lote y factura).`,
      { tipo: "ampliacion", seccion: section.codigo, cantidad, precio },
    );
    if (result) {
      onMessage(`Zona ${section.codigo} ampliada en ${cantidad} cupos. Lote y factura registrados.`);
      setDrafts({});
      await Promise.all([loadEvents(), loadShow()]);
    }
  }

  async function createZone(e) {
    e.preventDefault();
    if (!venue || !show) return;
    const codigo = normalizeCode(zone.codigo);
    const precio = Number(zone.precio);
    if (!codigo) { onMessage("Selecciona la zona nueva de la lista."); return; }
    if ((venue.secciones || []).some((item) => item.codigo === codigo)) {
      onMessage(`Ya existe una zona ${codigo} en este recinto. Usa las opciones de ampliar esa zona.`);
      return;
    }
    if (!(precio > 0)) { onMessage("El precio debe ser mayor a 0."); return; }

    if (zone.tipo === "general") {
      const cantidad = Number(zone.capacidad);
      if (!Number.isInteger(cantidad) || cantidad < 1) { onMessage("La capacidad debe ser al menos 1."); return; }
      const result = await createBatch(
        `Se creará la zona general ${codigo} con ${cantidad} cupos a ${money(precio)} (se genera lote y factura).`,
        { tipo: "nueva_seccion", seccion: codigo, cantidad, precio },
      );
      if (result) {
        onMessage(`Zona general ${codigo} creada con ${cantidad} cupos.`);
        await Promise.all([loadEvents(), loadShow()]);
      }
      return;
    }

    let structure;
    try {
      structure = buildNewZone({ ...zone, codigo });
    } catch (error) {
      onMessage(error.message);
      return;
    }
    const units = zoneUnits(structure);
    const label = zone.tipo === "numerada" ? `${units} sillas numeradas` : `${units} mesas`;
    // Paso 1: el lote registra la zona con su precio en la función (y la factura).
    const batch = await createBatch(
      `Se creará la zona ${codigo} con ${label} a ${money(precio)} (se genera lote y factura).`,
      { tipo: "nueva_seccion", seccion: codigo, cantidad: units, precio },
    );
    if (!batch) return;
    // Paso 2: se le da la forma real (filas/sillas o mesas) en el recinto.
    setBusy(true);
    try {
      const fresh = await safeCall(() => api.venues.get(show.recintoId));
      const secciones = fresh && cleanSections(fresh.data.secciones).map((item) => (item.codigo === codigo ? structure : item));
      const result = secciones && await safeCall(() => api.venues.update(show.recintoId, { secciones }));
      onMessage(result
        ? `Zona ${codigo} creada con ${label}. Ya aparece en el mapa de la función.`
        : `El lote de ${codigo} se creó, pero no se pudo dar forma ${zone.tipo}; quedó como zona general. Reintenta desde aquí.`);
      if (result) setZone((current) => ({ ...current, codigo: "" }));
      await Promise.all([loadEvents(), loadShow()]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="admin-grid">
      <div className="admin-form card">
        <div className="form-title">
          <span>Escenario</span>
          <h3>Ampliar sillas y zonas</h3>
          <p>Habilita más sillas en una zona existente o crea zonas nuevas, incluso con el evento publicado. Solo se puede agregar: lo vendido no se toca.</p>
        </div>
        <label>Evento
          <select value={eventId} onChange={(e) => { setEventId(e.target.value); setFuncionId(""); }}>
            <option value="">Seleccionar evento</option>
            {events.map((item) => <option value={item._id} key={item._id}>{item.nombre} · {item.estado}</option>)}
          </select>
        </label>
        {event && (
          <label>Función
            <select value={funcionId} onChange={(e) => setFuncionId(e.target.value)}>
              <option value="">Seleccionar función</option>
              {shows.map((item) => (
                <option value={item.funcionId} key={item.funcionId}>
                  {item.ciudad} · {new Date(item.fechaHora).toLocaleString("es-CO")}
                </option>
              ))}
            </select>
          </label>
        )}
        {venue && (
          <p className="helper">
            Recinto: <strong>{venue.nombre}</strong> ({venue.ciudad}) · capacidad total {venue.capacidad_total ?? "-"}
            {sharedWith.length > 0 && <><br />⚠ También lo usan {sharedWith.length} función(es) más; los cambios de filas/mesas aplican a todas.</>}
          </p>
        )}

        {venue && (
          <form className="show-builder" onSubmit={createZone}>
            <h4>Agregar zona nueva</h4>
            <div className="two-columns">
              <label>Zona
                <ZoneCodeSelect value={zone.codigo} taken={(venue.secciones || []).map((item) => item.codigo)}
                  onChange={(codigo) => setZone({ ...zone, codigo, tipo: zoneOption(codigo)?.tipo || zone.tipo })} />
              </label>
              <label>Tipo
                <select value={zone.tipo} onChange={(e) => setZone({ ...zone, tipo: e.target.value })}>
                  <option value="numerada">Numerada (sillas)</option>
                  <option value="general">General (de pie)</option>
                  <option value="mesa">Mesas</option>
                </select>
              </label>
            </div>
            {zone.tipo === "numerada" && (
              <div className="two-columns">
                <label>Filas<input type="number" min="1" max="26" value={zone.filas} onChange={(e) => setZone({ ...zone, filas: e.target.value })} /></label>
                <label>Sillas por fila<input type="number" min="1" value={zone.sillasPorFila} onChange={(e) => setZone({ ...zone, sillasPorFila: e.target.value })} /></label>
              </div>
            )}
            {zone.tipo === "mesa" && (
              <div className="two-columns">
                <label>Mesas<input type="number" min="1" value={zone.mesas} onChange={(e) => setZone({ ...zone, mesas: e.target.value })} /></label>
                <label>Personas por mesa<input type="number" min="1" value={zone.capacidadMesa} onChange={(e) => setZone({ ...zone, capacidadMesa: e.target.value })} /></label>
              </div>
            )}
            {zone.tipo === "general" && (
              <label>Capacidad<input type="number" min="1" value={zone.capacidad} onChange={(e) => setZone({ ...zone, capacidad: e.target.value })} /></label>
            )}
            <label>Precio por {zone.tipo === "mesa" ? "mesa" : "entrada"}<input type="number" min="1" value={zone.precio} onChange={(e) => setZone({ ...zone, precio: e.target.value })} /></label>
            <p className="helper">El precio aplica a esta función. Se registra como lote “nueva sección” con su factura.</p>
            <button className="secondary" disabled={busy}>{busy ? "Guardando..." : "Crear zona"}</button>
          </form>
        )}
      </div>

      <div className="records card">
        <div className="form-title"><span>Zonas actuales</span><h3>{venue ? venue.nombre : "Selecciona una función"}</h3></div>
        {!venue && <p className="empty">Elige evento y función para ver y ampliar sus zonas.</p>}
        {venue && (venue.secciones || []).map((section) => {
          const st = stats.get(section.codigo);
          const price = prices[section.codigo];
          return (
            <article className="zone-card" key={section.codigo}>
              <header>
                <div>
                  <strong>{section.codigo}</strong>
                  <span>{section.tipo} · {price != null ? money(price) : "sin precio en esta función"}</span>
                </div>
                {st && <small>{st.disponibles} disp. · {st.vendidas} vendidas · {st.reservadas} reservadas</small>}
              </header>

              {section.tipo === "numerada" && (
                <>
                  <div className="zone-rows">
                    {(section.filas || []).map((row) => (
                      <div className="zone-row" key={row.fila}>
                        <span>Fila <strong>{row.fila}</strong> · {row.sillas} sillas</span>
                        <input type="number" min="1" aria-label={`Sillas a agregar en fila ${row.fila}`}
                          value={draft(`seats-${section.codigo}-${row.fila}`, 5)}
                          onChange={(e) => setDraft(`seats-${section.codigo}-${row.fila}`, e.target.value)} />
                        <button type="button" disabled={busy} onClick={() => {
                          const amount = Number(draft(`seats-${section.codigo}-${row.fila}`, 5));
                          patchVenue(`Se agregarán ${amount} sillas al final de la fila ${row.fila} de ${section.codigo}.`,
                            (secciones) => addSeatsToRow(secciones, section.codigo, row.fila, amount));
                        }}>+ sillas</button>
                      </div>
                    ))}
                  </div>
                  <div className="zone-row add">
                    <input placeholder="Fila" value={draft(`row-${section.codigo}`, nextName((section.filas || []).map((r) => r.fila)))}
                      onChange={(e) => setDraft(`row-${section.codigo}`, e.target.value)} />
                    <input type="number" min="1" value={draft(`rowseats-${section.codigo}`, section.filas?.[section.filas.length - 1]?.sillas || 10)}
                      onChange={(e) => setDraft(`rowseats-${section.codigo}`, e.target.value)} />
                    <button type="button" disabled={busy} onClick={() => {
                      const fila = String(draft(`row-${section.codigo}`, nextName((section.filas || []).map((r) => r.fila)))).trim();
                      const sillas = Number(draft(`rowseats-${section.codigo}`, section.filas?.[section.filas.length - 1]?.sillas || 10));
                      patchVenue(`Se agregará la fila ${fila} con ${sillas} sillas a ${section.codigo}.`,
                        (secciones) => addRow(secciones, section.codigo, fila, sillas));
                    }}>+ fila</button>
                  </div>
                </>
              )}

              {section.tipo === "mesa" && (
                <>
                  <p className="helper">{(section.mesas || []).map((t) => `${t.mesa} (${t.capacidad})`).join(" · ")}</p>
                  <div className="zone-row add">
                    <input placeholder="Mesa" value={draft(`table-${section.codigo}`, nextName((section.mesas || []).map((t) => t.mesa), { prefix: "M", numeric: true }))}
                      onChange={(e) => setDraft(`table-${section.codigo}`, e.target.value)} />
                    <input type="number" min="1" value={draft(`tablecap-${section.codigo}`, 4)}
                      onChange={(e) => setDraft(`tablecap-${section.codigo}`, e.target.value)} />
                    <button type="button" disabled={busy} onClick={() => {
                      const mesa = String(draft(`table-${section.codigo}`, nextName((section.mesas || []).map((t) => t.mesa), { prefix: "M", numeric: true }))).trim();
                      const capacidad = Number(draft(`tablecap-${section.codigo}`, 4));
                      patchVenue(`Se agregará la mesa ${mesa} (${capacidad} personas) a ${section.codigo}.`,
                        (secciones) => addTable(secciones, section.codigo, mesa, capacidad));
                    }}>+ mesa</button>
                  </div>
                </>
              )}

              {section.tipo === "general" && (
                <div className="zone-row add">
                  <span>Capacidad {section.capacidad}</span>
                  <input type="number" min="1" aria-label="Cupos a agregar" value={draft(`gen-${section.codigo}`, 50)}
                    onChange={(e) => setDraft(`gen-${section.codigo}`, e.target.value)} />
                  <input type="number" min="1" aria-label="Precio" title="Precio por cupo (reemplaza el precio actual de la zona en esta función)"
                    value={draft(`price-${section.codigo}`, price ?? 50000)}
                    onChange={(e) => setDraft(`price-${section.codigo}`, e.target.value)} />
                  <button type="button" disabled={busy} onClick={() => expandGeneral(section)}>+ cupos</button>
                </div>
              )}
            </article>
          );
        })}
      </div>
    </div>
  );
}
