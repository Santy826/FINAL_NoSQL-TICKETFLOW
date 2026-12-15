import { describe, expect, it } from "vitest";
import {
  defaultReportPreferences,
  moveVisibleReport,
  parseReportPreferences,
} from "./reportPreferences";

describe("preferencias del panel de reportes", () => {
  it("recupera un orden guardado, ignora reportes desconocidos y añade los faltantes", () => {
    expect(parseReportPreferences(
      JSON.stringify({ order: ["sales", "unknown", "sales"], hidden: ["top-seats", "unknown"] }),
      ["occupancy", "sales", "top-seats"],
    )).toEqual({
      order: ["sales", "occupancy", "top-seats"],
      hidden: ["top-seats"],
    });
  });

  it("usa el orden inicial si la preferencia guardada no es JSON válido", () => {
    expect(parseReportPreferences("{", ["occupancy", "sales"]))
      .toEqual(defaultReportPreferences(["occupancy", "sales"]));
  });

  it("reordena solo entre los reportes visibles y respeta los límites", () => {
    const order = ["occupancy", "sales", "top-seats"];
    expect(moveVisibleReport(order, ["occupancy", "top-seats"], "top-seats", -1))
      .toEqual(["top-seats", "sales", "occupancy"]);
    expect(moveVisibleReport(order, ["occupancy", "top-seats"], "occupancy", -1))
      .toBe(order);
  });
});
