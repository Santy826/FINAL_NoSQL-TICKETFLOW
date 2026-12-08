import * as React from "react";
import { ZONE_OPTIONS } from "../utils/venueEdit";

/* Lista desplegable de zonas permitidas; las que ya tiene el recinto salen deshabilitadas. */
export default function ZoneCodeSelect({ value, onChange, taken = [], placeholder = "Seleccionar zona" }) {
  const used = new Set(taken);
  const groups = [...new Set(ZONE_OPTIONS.map((item) => item.grupo))];
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{placeholder}</option>
      {groups.map((grupo) => (
        <optgroup label={grupo} key={grupo}>
          {ZONE_OPTIONS.filter((item) => item.grupo === grupo).map((item) => (
            <option value={item.codigo} key={item.codigo} disabled={used.has(item.codigo)}>
              {item.codigo}{used.has(item.codigo) ? " (ya existe)" : ""}
            </option>
          ))}
        </optgroup>
      ))}
    </select>
  );
}
