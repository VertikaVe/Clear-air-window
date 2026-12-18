/** State and event wiring. */
import { postJson, request } from "./api.js";
import { $, el, errorBox, replace } from "./dom.js";
import * as views from "./views.js";

const state = { place: null, places: [], config: null, sequence: 0 };
const tokens = {};
/** A request is current only if neither the place nor a newer request for the same panel has superseded it. */
const begin = (name) => { const t = (tokens[name] = (tokens[name] || 0) + 1); const seq = state.sequence; return () => t === tokens[name] && seq === state.sequence; };

const storage = {
  get(key) { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } },
  set(key, data) { try { localStorage.setItem(key, JSON.stringify(data)); } catch { /* private mode */ } },
};

function notify(message, isError = false) {
  const box = $("#notice");
  box.textContent = message || "";
  box.classList.toggle("error", isError);
  box.hidden = !message;
}

const params = () => ({ lat: state.place.lat, lon: state.place.lon, scale: $("#scale").value });

/** Load one panel; ignore the answer if the user has moved on since. */
async function panel(target, path, query, render) {
  const current = begin(target);
  replace(target, el("p", { class: "muted" }, "Loading…"));
  try {
    const data = await request(path, query);
    if (current()) { replace(target); render(data); }
  } catch (error) {
    if (current()) replace(target, errorBox(error.message));
  }
}

async function loadOverview() {
  const current = begin("overview");
  for (const target of ["#aqi", "#particles", "#weather"]) replace(target, el("p", { class: "muted" }, "Loading…"));
  try {
    const data = await request("overview", params());
    if (!current()) return;
    views.renderAir(data.air, $("#scale").value, data.errors.air);
    views.renderWeather(data.weather, data.errors.weather);
  } catch (error) {
    if (!current()) return;
    views.renderAir(null, $("#scale").value, error.message);
    views.renderWeather(null, error.message);
  }
}

function loadWindows() {
  if (!state.place) return;
  const form = new FormData($("#window-form"));
  panel("#windows", "windows", {
    ...params(),
    activity: form.get("activity"), duration: form.get("duration"),
    earliest: form.get("earliest"), latest: form.get("latest"),
    sensitive: form.get("sensitive") ? "1" : "0",
  }, views.renderWindows);
}

function loadStations() {
  if (!state.config?.stations_enabled) {
    replace("#stations", el("p", {}, "Data unavailable: station measurements are off. Add a free OpenAQ key as OPENAQ_API_KEY in .env and restart the server."));
    return;
  }
  panel("#stations", "stations", params(), views.renderStations);
}

async function loadHistory() {
  const current = begin("history");
  replace("#history-message", el("p", { class: "muted" }, "Loading…"));
  $("#history-charts").hidden = true;
  replace("#insights");
  replace("#history-table");
  try {
    const data = await request("history", { ...params(), days: $("#history-days").value });
    if (current()) views.renderHistory(data);
  } catch (error) {
    if (current()) replace("#history-message", errorBox(error.message));
  }
}

async function loadRecorded() {
  const current = begin("recorded");
  const saved = state.places.find((p) => Math.abs(p.latitude - state.place?.lat) < 0.001 && Math.abs(p.longitude - state.place?.lon) < 0.001);
  let snapshots = [];
  if (saved) {
    try {
      snapshots = (await request(`places/${saved.id}/snapshots`, { days: 7 })).snapshots;
    } catch (error) {
      notify(error.message, true);
    }
  }
  if (current()) views.renderRecorded(snapshots);
}

function loadAll() {
  if (!state.place) return;
  state.sequence += 1;
  notify("");
  $("#welcome").hidden = true;
  $("#dashboard").hidden = false;
  $("#place-name").textContent = state.place.name;
  loadOverview();
  loadWindows();
  loadStations();
  loadHistory();
  loadRecorded();
}

function select(place) {
  state.place = { name: place.name, lat: Number(place.lat), lon: Number(place.lon) };
  storage.set("caw.place", state.place);
  $("#search-results").hidden = true;
  loadAll();
}

// -- saved places and comparison ----------------------------------------------
function renderPlaces() {
  if (!state.places.length) {
    replace("#places", el("p", {}, "No saved places yet. Choose a place and press “Save place”; save two or more to compare."));
    return;
  }
  replace("#places", el("p", { class: "chips" }, ...state.places.map((p) => el("span", {},
    el("button", { type: "button", class: "secondary", onClick: () => select({ name: p.name, lat: p.latitude, lon: p.longitude }) }, p.name),
    el("button", { type: "button", class: "secondary", "aria-label": `Remove ${p.name}`, onClick: () => removePlace(p) }, "✕")))),
  state.places.length < 2 ? el("p", { class: "muted" }, "Save one more place to compare.") : null,
  state.places.length > 6 ? el("p", { class: "muted" }, "Comparing the first six saved places.") : null);
}

async function loadComparison() {
  if (state.places.length < 2) {
    replace("#compare");
    $("#compare-chart-box").hidden = true;
    return;
  }
  const current = begin("compare");
  const query = new URLSearchParams({ scale: $("#scale").value });
  for (const p of state.places.slice(0, 6)) query.append("p", `${p.latitude},${p.longitude},${p.name}`);
  replace("#compare", el("p", { class: "muted" }, "Loading…"));
  try {
    const data = await request("compare", query);
    if (current()) views.renderComparison(data);
  } catch (error) {
    if (!current()) return;
    replace("#compare", errorBox(error.message));
    $("#compare-chart-box").hidden = true;
  }
}

async function loadPlaces() {
  try {
    state.places = (await request("places")).places;
    renderPlaces();
    loadComparison();
    if (state.place) loadRecorded();
  } catch (error) {
    replace("#places", errorBox(error.message));
  }
}

async function removePlace(place) {
  try {
    await request(`places/${place.id}`, {}, { method: "DELETE" });
    await loadPlaces();
    if (state.place) loadRecorded();
  } catch (error) {
    notify(error.message, true);
  }
}

// -- events ---------------------------------------------------------------------
$("#search-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const list = $("#search-results");
  list.hidden = false;
  replace("#search-results", el("li", {}, "Searching…"));
  try {
    const { results } = await request("search", { q: $("#search-input").value.trim() });
    replace("#search-results", ...(results.length
      ? results.map((r) => el("li", {}, el("button", { type: "button", onClick: () => select(r) }, `${r.name}${r.region ? `, ${r.region}` : ""}`)))
      : [el("li", {}, "No matching places found.")]));
  } catch (error) {
    replace("#search-results", el("li", {}, error.message));
  }
});

document.addEventListener("click", (event) => {
  if (!$("#search-form").contains(event.target)) $("#search-results").hidden = true;
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") $("#search-results").hidden = true;
});

$("#locate").addEventListener("click", () => {
  if (!navigator.geolocation) return notify("Your browser cannot share a location. Search for a place instead.", true);
  notify("Finding your location…");
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => select({ name: "My location", lat: coords.latitude.toFixed(4), lon: coords.longitude.toFixed(4) }),
    () => notify("Location was not shared. Search for a place instead.", true),
    { timeout: 10000, maximumAge: 300000 },
  );
});

for (const button of document.querySelectorAll("#welcome [data-lat]")) {
  button.addEventListener("click", () => select(button.dataset));
}
$("#save-place").addEventListener("click", async () => {
  const name = state.place.name === "My location" ? window.prompt("Name this place", "Home") : state.place.name;
  if (!name) return;
  try {
    await postJson("places", { name, lat: state.place.lat, lon: state.place.lon });
    notify(`Saved ${name}.`);
    await loadPlaces();
    loadRecorded();
  } catch (error) {
    notify(error.message, true);
  }
});
$("#refresh").addEventListener("click", () => { loadAll(); loadComparison(); });
$("#scale").addEventListener("change", () => { storage.set("caw.scale", $("#scale").value); loadAll(); loadComparison(); });
$("#history-days").addEventListener("change", () => loadHistory());
$("#window-form").addEventListener("change", loadWindows);
$("#window-form").addEventListener("submit", (event) => event.preventDefault());

async function start() {
  try {
    state.config = await request("config");
  } catch (error) {
    notify(error.message, true);
    return;
  }
  $("#scale").value = storage.get("caw.scale") || state.config.default_scale;
  const last = storage.get("caw.place");
  if (last && Number.isFinite(last.lat) && Number.isFinite(last.lon)) select(last);
  loadPlaces();
}

start();
