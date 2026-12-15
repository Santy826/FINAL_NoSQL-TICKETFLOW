export const REPORT_PREFERENCES_KEY = "ticketflow_report_preferences";

export function defaultReportPreferences(reportNames) {
  return { order: [...reportNames], hidden: [] };
}

export function parseReportPreferences(raw, reportNames) {
  const defaults = defaultReportPreferences(reportNames);
  if (!raw) return defaults;

  let saved;
  try {
    saved = JSON.parse(raw);
  } catch {
    return defaults;
  }

  const validNames = new Set(reportNames);
  const order = Array.isArray(saved?.order)
    ? [...new Set(saved.order.filter((name) => validNames.has(name)))]
    : [];
  const hidden = Array.isArray(saved?.hidden)
    ? [...new Set(saved.hidden.filter((name) => validNames.has(name)))]
    : [];

  return {
    order: [...order, ...reportNames.filter((name) => !order.includes(name))],
    hidden,
  };
}

export function moveVisibleReport(order, visibleNames, name, offset) {
  const visibleOrder = order.filter((item) => visibleNames.includes(item));
  const currentIndex = visibleOrder.indexOf(name);
  const targetIndex = currentIndex + offset;
  if (currentIndex < 0 || targetIndex < 0 || targetIndex >= visibleOrder.length) return order;

  const next = [...order];
  const currentPosition = next.indexOf(visibleOrder[currentIndex]);
  const targetPosition = next.indexOf(visibleOrder[targetIndex]);
  [next[currentPosition], next[targetPosition]] = [next[targetPosition], next[currentPosition]];
  return next;
}
