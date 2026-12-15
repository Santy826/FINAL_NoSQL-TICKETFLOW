import { describe, expect, it } from "vitest";
import {
  attendanceReportSections,
  flattenReportRows,
  reportColumns,
} from "./reportTable";

describe("filas de reportes", () => {
  it("expone la sección y silla agrupadas en el ranking de más vendidas", () => {
    expect(flattenReportRows("top-seats", [
      { _id: { seccion: "PLATEA", silla: "A-12" }, ventas: 4 },
    ])).toEqual([
      { seccion: "PLATEA", silla: "A-12", ventas: 4 },
    ]);
  });

  it("sigue ocultando identificadores internos cuando no forman parte del reporte", () => {
    expect(flattenReportRows("occupancy", [{ _id: "interno", funcionId: "fn_1", vendidas: 3 }]))
      .toEqual([{ funcionId: "fn_1", vendidas: 3 }]);
  });

  it("prioriza función y sección sin descartar columnas de ocupación o inventario", () => {
    const occupancy = [{ funcionId: "fn_1", tipo: "numerada", seccion: "PLATEA", capacidad: 100, vendidas: 5 }];
    expect(reportColumns("occupancy", occupancy).slice(0, 3))
      .toEqual(["funcionId", "seccion", "capacidad"]);
    expect(reportColumns("occupancy", occupancy)).toContain("tipo");

    const inventory = [{ funcionId: "fn_1", seccion: "PLATEA", precio: 1000, valorInventario: 5000 }];
    expect(reportColumns("inventory-value", inventory))
      .toEqual(["funcionId", "seccion", "precio", "valorInventario"]);
  });

  it("conserva los datos identificadores que vienen dentro de _id", () => {
    expect(flattenReportRows("sales", [{ _id: "2026-12-01", boletas: 3, ordenes: 2, ingresos: 100 }]))
      .toEqual([{ fecha: "2026-12-01", boletas: 3, ordenes: 2, ingresos: 100 }]);
    expect(flattenReportRows("sales-by-type", [{ _id: "musica", boletas: 3, ingresos: 100 }]))
      .toEqual([{ categoria: "musica", boletas: 3, ingresos: 100, porEdad: undefined }]);
    expect(flattenReportRows("refunds", [{ _id: "aprobada", cantidad: 1, monto: 100 }]))
      .toEqual([{ estado: "aprobada", cantidad: 1, monto: 100 }]);
    expect(flattenReportRows("revenue", [{
      _id: "org_1",
      organizador: { razonSocial: "Eventos S.A.S." },
      ventasBrutas: 500,
      reembolsos: 100,
      ingresoNeto: 400,
    }])).toEqual([{
      organizador: "Eventos S.A.S.",
      ventasBrutas: 500,
      reembolsos: 100,
      ingresoNeto: 400,
    }]);
  });

  it("separa la asistencia por función y por puerta en tablas distintas", () => {
    expect(attendanceReportSections([
      { porFuncion: [{ funcionId: "fn_1", vendidas: 4 }], porPuerta: [{ puerta: "NORTE", asistentes: 2 }] },
    ])).toEqual([
      { key: "porFuncion", label: "Por función", rows: [{ funcionId: "fn_1", vendidas: 4 }] },
      { key: "porPuerta", label: "Por puerta y hora", rows: [{ puerta: "NORTE", asistentes: 2 }] },
    ]);
  });
});
