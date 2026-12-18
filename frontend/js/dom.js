/** DOM helpers. Text is always set as text, never parsed as HTML. */
export const $ = (selector) => document.querySelector(selector);

export function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name === "onClick") node.addEventListener("click", value);
    else if (value !== null && value !== undefined && value !== false) node.setAttribute(name, value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

export function replace(target, ...children) {
  $(target).replaceChildren(...children.filter(Boolean));
}

export const UNAVAILABLE = "Data unavailable";

export function value(number, unit = "") {
  if (number === null || number === undefined) return UNAVAILABLE;
  return `${Math.round(number * 10) / 10}${unit ? ` ${unit}` : ""}`;
}

export function table(headings, rows) {
  return el("table", {},
    el("thead", {}, el("tr", {}, ...headings.map((h) => el("th", { scope: "col" }, h)))),
    el("tbody", {}, ...rows.map((row) => el("tr", {}, ...row.map((cell) => el("td", {}, cell))))));
}

export function errorBox(message) {
  return el("p", { class: "inline-error", role: "alert" }, message);
}

export function badge(kind, label) {
  return el("span", { class: `badge ${kind}` }, label);
}

/** Instant in the viewer's own time zone, with the zone named. */
export function instant(iso) {
  if (!iso) return UNAVAILABLE;
  return new Date(iso).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZoneName: "short" });
}

/** "YYYY-MM-DDTHH:MM" wall-clock time at the selected place; no zone conversion. */
export function placeTime(local) {
  const date = new Date(`${local}:00Z`);
  return date.toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit", timeZone: "UTC" });
}

export function age(freshness) {
  const minutes = freshness?.age_minutes;
  if (minutes === null || minutes === undefined) return "age unknown";
  if (minutes < 60) return `${minutes} min old`;
  if (minutes < 2880) return `${Math.round(minutes / 60)} h old`;
  return `${Math.round(minutes / 1440)} days old`;
}
