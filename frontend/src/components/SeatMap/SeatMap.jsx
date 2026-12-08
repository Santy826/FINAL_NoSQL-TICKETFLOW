import * as React from "react";
import { useEffect, useMemo, useRef, useState } from "react";
import { buildLayout, point, sectorPath } from "./layout";
import "./SeatMap.css";

/*
  Mapa de sillas con forma de estadio, conectado a la disponibilidad del backend.

  <SeatMap
    availability={data}               // respuesta de GET /api/v1/shows/{id}/availability
    prices={funcion.precios}          // { CODIGO: precio }
    selectedIds={['NORTE-1-4', ...]}  // sillas/mesas en el carrito
    generalQuantities={{ ORIENTAL: 2 }}
    onSeatClick={(codigoSeccion, { silla, estado }) => ...}
    onGeneralClick={(codigoSeccion) => ...}
  />
*/

const SEAT = "M-3.6-3.3h7.2v4.3h-7.2zM-3.6 1.9h7.2v1.7h-7.2z"; // cojín + espaldar
const STATE_LABEL = { libre: "Disponible", reservada: "Reservada", vendida: "Vendida" };
const money = (n) => (n == null ? "Sin precio" : `$ ${Number(n).toLocaleString("es-CO")}`);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const EMPTY_OBJ = {};
const EMPTY_LIST = [];
const cssEscape = (value) => (window.CSS?.escape ? window.CSS.escape(value) : String(value).replace(/"/g, '\\"'));

export default function SeatMap({
  availability,
  prices = EMPTY_OBJ,
  selectedIds = EMPTY_LIST,
  generalQuantities = EMPTY_OBJ,
  onSeatClick,
  onGeneralClick,
}) {
  const layout = useMemo(() => buildLayout(availability?.secciones || [], prices), [availability, prices]);
  const home = layout.view;
  const homeKey = `${availability?.funcionId}|${home.x}|${home.y}|${home.w}|${home.h}`;

  const [vb, setVb] = useState(home);
  const [is3D, setIs3D] = useState(false);
  const [hoverTier, setHoverTier] = useState(null);
  const [tip, setTip] = useState(null);
  const [dragging, setDragging] = useState(false);
  const wrapRef = useRef(null), svgRef = useRef(null), vbRef = useRef(home), homeRef = useRef(home), anim = useRef(0);
  const drag = useRef(null), moved = useRef(false);

  const { sections } = layout;
  const hasMap = sections.length > 0;
  const seatById = useMemo(() => new Map(sections.flatMap((s) => s.seats.map((x) => [x.silla, x]))), [sections]);
  const sectionById = useMemo(() => new Map(sections.map((s) => [s.id, s])), [sections]);
  const selected = useMemo(() => new Set(selectedIds), [selectedIds]);

  /* ---------- zoom y arrastre ---------- */
  const set = (v) => { vbRef.current = v; setVb(v); };

  // Al cambiar de función (o de forma del recinto) se vuelve a la vista completa;
  // al refrescar la misma función se conserva el zoom del usuario.
  useEffect(() => {
    homeRef.current = home;
    cancelAnimationFrame(anim.current);
    set(home);
  }, [homeKey]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => () => cancelAnimationFrame(anim.current), []);

  const animateTo = (t) => {
    cancelAnimationFrame(anim.current);
    const s = vbRef.current, t0 = performance.now();
    const step = (now) => {
      const k = 1 - Math.pow(1 - Math.min(1, (now - t0) / 500), 3);
      set({ x: s.x + (t.x - s.x) * k, y: s.y + (t.y - s.y) * k, w: s.w + (t.w - s.w) * k, h: s.h + (t.h - s.h) * k });
      if (k < 1) anim.current = requestAnimationFrame(step);
    };
    anim.current = requestAnimationFrame(step);
  };
  const fit = (b) => {
    const h0 = homeRef.current;
    let w = b.width + 48, h = b.height + 48;
    if (w / h > h0.w / h0.h) h = (w * h0.h) / h0.w; else w = (h * h0.w) / h0.h;
    return { x: b.x + b.width / 2 - w / 2, y: b.y + b.height / 2 - h / 2, w, h };
  };
  const zoomBy = (f) => {
    const v = vbRef.current, w = clamp(v.w * f, 110, homeRef.current.w * 1.4), h = (v.h * w) / v.w;
    animateTo({ x: v.x + v.w / 2 - w / 2, y: v.y + v.h / 2 - h / 2, w, h });
  };
  const zoomToSection = (id) => {
    const g = svgRef.current?.querySelector(`[data-sec="${cssEscape(id)}"]`);
    if (g) animateTo(fit(g.getBBox()));
  };

  useEffect(() => {
    const wrap = wrapRef.current, svg = svgRef.current;
    if (!wrap || !svg) return undefined;
    const onWheel = (e) => {
      e.preventDefault();
      cancelAnimationFrame(anim.current);
      const v = vbRef.current;
      let pt = { x: v.x + v.w / 2, y: v.y + v.h / 2 };
      if (!wrap.querySelector(".is3d")) { // en 2D el zoom va hacia el cursor
        const p = svg.createSVGPoint(); p.x = e.clientX; p.y = e.clientY;
        pt = p.matrixTransform(svg.getScreenCTM().inverse());
      }
      const w = clamp(v.w * (e.deltaY > 0 ? 1.15 : 1 / 1.15), 110, homeRef.current.w * 1.4), k = w / v.w;
      set({ x: pt.x - (pt.x - v.x) * k, y: pt.y - (pt.y - v.y) * k, w, h: v.h * k });
    };
    const onDown = (e) => {
      if (e.target.closest(".sm-zoom")) return;
      drag.current = { x: e.clientX, y: e.clientY, vb: vbRef.current }; moved.current = false;
    };
    const onMove = (e) => {
      const d = drag.current; if (!d) return;
      const dx = e.clientX - d.x, dy = e.clientY - d.y;
      if (!moved.current && Math.hypot(dx, dy) < 5) return;
      if (!moved.current) { moved.current = true; setDragging(true); setTip(null); }
      const v = vbRef.current, sc = Math.max(v.w / svg.clientWidth, v.h / svg.clientHeight);
      set({ ...v, x: d.vb.x - dx * sc, y: d.vb.y - dy * sc });
    };
    const onUp = () => { drag.current = null; setDragging(false); };
    wrap.addEventListener("wheel", onWheel, { passive: false });
    wrap.addEventListener("pointerdown", onDown);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    return () => {
      wrap.removeEventListener("wheel", onWheel); wrap.removeEventListener("pointerdown", onDown);
      window.removeEventListener("pointermove", onMove); window.removeEventListener("pointerup", onUp);
    };
  }, [hasMap]);

  /* ---------- clic y tooltip (un solo manejador para todas las sillas) ---------- */
  const handleClick = (e) => {
    if (moved.current) return;
    const seatEl = e.target.closest("[data-id]");
    if (seatEl) {
      const seat = seatById.get(seatEl.dataset.id);
      const section = seat && sectionById.get(seat.sectionId);
      if (seat && section && section.price != null && (seat.estado === "libre" || selected.has(seat.silla))) {
        onSeatClick?.(section.id, { silla: seat.silla, estado: seat.estado });
      }
      return;
    }
    const g = e.target.closest(".sm-sec");
    if (!g) return;
    const s = sectionById.get(g.dataset.sec);
    if (!s) return;
    if (s.type === "general") {
      const inCart = Number(generalQuantities[s.id] || 0);
      if (s.price != null && s.available - inCart > 0) onGeneralClick?.(s.id);
    } else {
      animateTo(fit(g.getBBox()));
    }
  };
  const handleMove = (e) => {
    if (drag.current && moved.current) return;
    const r = wrapRef.current.getBoundingClientRect();
    const pos = { left: e.clientX - r.left, top: e.clientY - r.top };
    const seatEl = e.target.closest("[data-id]");
    const gen = e.target.closest(".sm-sec.general");
    if (seatEl) {
      const seat = seatById.get(seatEl.dataset.id);
      if (seat) setTip({ pos, seat, section: sectionById.get(seat.sectionId) });
    } else if (gen) {
      setTip({ pos, zone: sectionById.get(gen.dataset.sec) });
    } else {
      setTip(null);
    }
  };

  /* ---------- dibujo (memorizado: el zoom no vuelve a pintar las sillas) ---------- */
  const drawing = useMemo(() => sections.map((s, index) => {
    const cls = `sm-sec ${s.type}${hoverTier === s.id ? " hl" : ""}${s.price == null ? " noprice" : ""}`;
    const seatCls = (x) => "sm-seat"
      + (x.estado === "vendida" ? " sold" : x.estado === "reservada" ? " held" : "")
      + (selected.has(x.silla) ? " sel" : "");

    if (s.type === "general") {
      const patternId = `sm-h-${index}`;
      const inCart = Number(generalQuantities[s.id] || 0);
      const pattern = (
        <defs>
          <pattern id={patternId} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill={s.color} /><rect width="2.4" height="6" fill="#fff" opacity=".22" />
          </pattern>
        </defs>
      );
      let shape, cx, cy, rot = 0, big;
      if (s.kind === "arc") {
        const am = (s.a0 + s.a1) / 2;
        [cx, cy] = point((s.r0 + s.r1) / 2, am);
        rot = (am + 450) % 360; if (rot > 90 && rot < 270) rot -= 180;
        big = true;
        shape = <path className="bg" d={sectorPath(s.r0, s.r1, s.a0, s.a1)} fill={`url(#${patternId})`} stroke={s.color} />;
      } else {
        cx = s.x + s.w / 2; cy = s.y + s.h / 2; big = s.h > 40;
        shape = <rect className="bg" x={s.x} y={s.y} width={s.w} height={s.h} rx="5" fill={`url(#${patternId})`} stroke={s.color} />;
      }
      return (
        <g key={s.id} className={cls} data-sec={s.id}>
          {pattern}{shape}
          <g transform={`rotate(${rot} ${cx} ${cy})`}>
            <text className="sm-label" x={cx} y={cy - (big ? 6 : 0)} fontSize={big ? 11 : 9}>{s.tier.toUpperCase()}</text>
            {big && (
              <text className="sm-label" x={cx} y={cy + 8} fontSize="7" opacity=".9">
                GENERAL · {s.available.toLocaleString("es-CO")} DISP.{inCart ? ` · ${inCart} EN CARRITO` : ""}
              </text>
            )}
          </g>
        </g>
      );
    }

    let shape, label;
    if (s.kind === "arc") {
      const am = (s.a0 + s.a1) / 2, [lx, ly] = point(s.r1 + (s.outer ? 13 : 9), am);
      let rot = (am + 450) % 360; if (rot > 90 && rot < 270) rot -= 180;
      shape = <path className="bg" d={sectorPath(s.r0 - 4, s.r1 + 4, s.a0 - 1.2, s.a1 + 1.2)} fill={s.color} fillOpacity=".16" stroke={s.color} strokeOpacity=".6" />;
      label = <text className="sm-label" x={lx} y={ly} fontSize={s.outer ? 11 : 8} style={{ fill: s.color }} transform={`rotate(${rot} ${lx} ${ly})`}>{s.tier.toUpperCase()}</text>;
    } else {
      shape = <rect className="bg" x={s.x} y={s.y} width={s.w} height={s.h} rx="5" fill={s.color} fillOpacity=".16" stroke={s.color} strokeOpacity=".6" />;
      label = <text className="sm-label" x={s.x + s.w / 2} y={s.y + 9} fontSize="8" style={{ fill: s.color }}>{s.tier.toUpperCase()}{s.type === "mesa" ? " · MESAS" : ""}</text>;
    }

    return (
      <g key={s.id} className={cls} data-sec={s.id} style={{ "--c": s.color }}>
        {shape}{label}
        {s.type === "mesa"
          ? s.seats.map((x) => (
            <g key={x.silla} data-id={x.silla} className={`sm-table ${seatCls(x)}`}>
              <circle cx={x.x} cy={x.y} r={x.radius} />
              <text className="sm-label sm-table-label" x={x.x} y={x.y} fontSize={Math.max(5, x.radius * 0.7)}>{x.num}</text>
            </g>
          ))
          : s.seats.map((x) => (
            <path key={x.silla} d={SEAT} data-id={x.silla} className={seatCls(x)}
              transform={`translate(${x.x.toFixed(1)} ${x.y.toFixed(1)}) rotate(${x.rot.toFixed(1)}) scale(${x.scale.toFixed(2)})`} />
          ))}
      </g>
    );
  }), [sections, selected, hoverTier, generalQuantities]);

  const tiers = useMemo(
    () => [...sections].sort((a, b) => (b.price ?? -1) - (a.price ?? -1)),
    [sections],
  );

  if (!hasMap) {
    return <p className="empty">Esta función no tiene secciones configuradas.</p>;
  }

  const { floor, stage } = layout;
  return (
    <div className="sm">
      <div className="sm-head">
        <div className="sm-states">
          <span><i className="st-free" />Disponible</span>
          <span><i className="st-sel" />Seleccionada</span>
          <span><i className="st-held" />Reservada</span>
          <span><i className="st-sold" />Vendida</span>
        </div>
        <div className="sm-seg">
          <button type="button" className={!is3D ? "on" : ""} onClick={() => setIs3D(false)}>Plano 2D</button>
          <button type="button" className={is3D ? "on" : ""} onClick={() => setIs3D(true)}>Perspectiva 3D</button>
        </div>
      </div>

      <div ref={wrapRef} className={"sm-wrap" + (dragging ? " dragging" : "")}>
        <div className={"sm-tilt" + (is3D ? " is3d" : "")}>
          <svg ref={svgRef} viewBox={`${vb.x} ${vb.y} ${vb.w} ${vb.h}`} className={hoverTier ? "sm-focus" : ""}
            onClick={handleClick} onPointerMove={handleMove} onPointerLeave={() => setTip(null)}>
            <rect x={floor.x - 10} y={floor.y} width={floor.w + 20} height={floor.h} rx="14" fill="#1a2130" stroke="#2c3547" />
            {layout.fieldFree.h > 50 && (
              <text className="sm-label" x={floor.x + floor.w / 2} y={layout.fieldFree.y + layout.fieldFree.h / 2} fontSize="16" opacity=".18">CAMPO</text>
            )}
            {drawing}
            <g>
              <rect x={stage.x} y={stage.y} width={stage.w} height={stage.h} rx="8" fill="#f8fafc" stroke="#0b0e14" strokeWidth="3" />
              <text className="sm-label" x={stage.x + stage.w / 2} y={stage.y + stage.h / 2} fontSize="14" style={{ fill: "#0b0e14" }}>{stage.label}</text>
            </g>
          </svg>
        </div>

        {tip && (
          <div className="sm-tip" style={tip.pos}>
            {tip.seat ? (
              <>
                <b>{tip.section?.tier}</b>
                {tip.section?.type === "mesa"
                  ? <>Mesa {tip.seat.num}</>
                  : <>Fila {tip.seat.row || "-"} · Silla {tip.seat.num}</>}
                <br />
                {selected.has(tip.seat.silla)
                  ? <span className="p">En tu carrito · {money(tip.section?.price)}</span>
                  : tip.seat.estado !== "libre"
                    ? <span className="x">{STATE_LABEL[tip.seat.estado] || "No disponible"}</span>
                    : tip.section?.price == null
                      ? <span className="x">Sin precio para esta función</span>
                      : <span className="p">{money(tip.section.price)}</span>}
              </>
            ) : tip.zone ? (
              <>
                <b>{tip.zone.tier} · General</b>
                {tip.zone.available.toLocaleString("es-CO")} disponibles
                {generalQuantities[tip.zone.id] ? ` · ${generalQuantities[tip.zone.id]} en carrito` : ""}
                <br />
                {tip.zone.price == null
                  ? <span className="x">Sin precio para esta función</span>
                  : <><span className="p">{money(tip.zone.price)}</span> · clic para agregar 1</>}
              </>
            ) : null}
          </div>
        )}

        <div className="sm-zoom">
          <button type="button" onClick={() => zoomBy(1 / 1.5)} title="Acercar">+</button>
          <button type="button" onClick={() => zoomBy(1.5)} title="Alejar">−</button>
          <button type="button" onClick={() => animateTo(homeRef.current)} title="Ver todo">⤢</button>
        </div>
      </div>

      <div className="sm-legend">
        {tiers.map((t) => (
          <button type="button" key={t.id} className="sm-chip" style={{ "--c": t.color }}
            onMouseEnter={() => setHoverTier(t.id)} onMouseLeave={() => setHoverTier(null)} onClick={() => zoomToSection(t.id)}>
            <i /><b>{t.tier}</b><span>{money(t.price)} · {t.available.toLocaleString("es-CO")} disp.</span>
          </button>
        ))}
      </div>
    </div>
  );
}
