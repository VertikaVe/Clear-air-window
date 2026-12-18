/** Rendering for each dashboard panel. */
import { draw } from "./charts.js";
import { $, age, badge, el, errorBox, instant, placeTime, replace, table, UNAVAILABLE, value } from "./dom.js";

const SCALE_LABELS = { us: "US AQI", eu: "European AQI", in: "India NAQI (calculated)" };

const freshnessBadge = (f) => badge(f?.status || "unknown", `${f?.status || "unknown"} · ${age(f)}`);

const staleNote = (data) => data.served_stale
  ? el("p", { class: "inline-error" }, `The provider is not responding. Showing data fetched ${instant(data.fetched_at)}.`)
  : null;

export function renderAir(air, scale, errorMessage) {
  if (!air) {
    const message = errorMessage || UNAVAILABLE;
    replace("#aqi", errorBox(`${UNAVAILABLE}: ${message}`));
    replace("#particles", errorBox(`${UNAVAILABLE}: ${message}`));
    draw("forecast-chart", "line", [], []);
    replace("#forecast-table");
    $("#uncertainty").textContent = "";
    return;
  }
  const aqi = air.aqi;
  const other = [["US AQI", air.us_aqi], ["European AQI", air.european_aqi]]
    .filter(([label]) => label !== SCALE_LABELS[scale]);
  replace("#aqi",
    aqi
      ? el("div", {},
        el("p", { class: "big" }, String(aqi.value), el("span", { class: "unit" }, aqi.system)),
        badge(aqi.category, aqi.label),
        el("p", {}, aqi.explanation),
        el("p", {}, el("strong", {}, aqi.advice), ` Sensitive groups: ${aqi.sensitive_advice}`),
        aqi.dominant_pollutant ? el("p", { class: "muted" }, `Main pollutant: ${aqi.dominant_pollutant}`) : null)
      : el("p", {}, `${SCALE_LABELS[scale]}: ${UNAVAILABLE}`),
    el("p", { class: "muted" }, other.map(([label, i]) => `${label}: ${i ? `${i.value} (${i.label})` : UNAVAILABLE}`).join(" · ")));
  replace("#particles",
    el("dl", {},
      el("dt", {}, "PM2.5"), el("dd", {}, value(air.pm2_5, "µg/m³")),
      el("dt", {}, "PM10"), el("dd", {}, value(air.pm10, "µg/m³"))),
    el("p", {}, freshnessBadge(air.freshness)),
    el("p", { class: "muted" }, `Source: ${air.source}`),
    el("p", { class: "muted" }, `Forecast hour: ${instant(air.observed_at)}. Fetched: ${instant(air.fetched_at)}.`),
    staleNote(air));

  const labels = air.forecast.map((h) => placeTime(h.time));
  draw("forecast-chart", "line", labels, [["PM2.5", air.forecast.map((h) => h.pm2_5)], ["PM10", air.forecast.map((h) => h.pm10)]]);
  replace("#forecast-table", table(["Time at place", "PM2.5", "PM10", "US AQI", "European AQI"],
    air.forecast.map((h) => [placeTime(h.time), value(h.pm2_5), value(h.pm10), value(h.us_aqi), value(h.european_aqi)])));
  $("#uncertainty").textContent = `Forecast limitations: ${air.uncertainty}`;
}

export function renderWeather(weather, errorMessage) {
  if (!weather) {
    replace("#weather", errorBox(`${UNAVAILABLE}: ${errorMessage || "weather could not be loaded"}`));
    draw("weather-chart", "line", [], []);
    return;
  }
  replace("#weather",
    el("p", { class: "big" }, value(weather.temperature_2m, "°C")),
    el("dl", {},
      el("dt", {}, "Feels like"), el("dd", {}, value(weather.apparent_temperature, "°C")),
      el("dt", {}, "Humidity"), el("dd", {}, value(weather.relative_humidity_2m, "%")),
      el("dt", {}, "Wind"), el("dd", {}, value(weather.wind_speed_10m, "km/h")),
      el("dt", {}, "Precipitation"), el("dd", {}, value(weather.precipitation, "mm"))),
    el("p", {}, freshnessBadge(weather.freshness)),
    el("p", { class: "muted" }, `Source: ${weather.source}. Updated: ${instant(weather.observed_at)}.`),
    staleNote(weather));
  draw("weather-chart", "line", weather.hourly.map((h) => placeTime(h.time)),
    [["Temperature °C", weather.hourly.map((h) => h.temperature_2m)]]);
}

export function renderWindows(data) {
  if (!data.windows.length) {
    replace("#windows", el("p", {}, data.caution || UNAVAILABLE));
    return;
  }
  replace("#windows",
    data.caution ? el("p", { class: "inline-error" }, data.caution) : null,
    el("ol", { class: "windows" }, ...data.windows.map((w, i) => el("li", {},
      el("span", { class: "muted" }, i === 0 ? "Best available" : `Alternative ${i}`),
      el("strong", {}, `${placeTime(w.local_start)} – ${placeTime(w.local_end)}`),
      badge(w.category, `Particle level: ${w.label}`),
      el("p", {}, w.cleaner_than_typical_percent > 0
        ? `Particle score ${w.cleaner_than_typical_percent}% lower than the average of the hours compared.`
        : "No cleaner than the average of the hours compared."),
      el("p", { class: "muted" }, `PM2.5 ${value(w.pm2_5)} · PM10 ${value(w.pm10)} µg/m³ · feels like ${value(w.feels_like, "°C")}${w.weather_notes.length ? ` · ${w.weather_notes.join(", ")}` : ""}`)))),
    data.weather_considered ? null : el("p", { class: "inline-error" }, "Weather data is unavailable, so only pollution was compared."),
    el("p", { class: "muted" }, "Times are local to the selected place. Ranking uses hourly forecast particles plus weather; it is a comparison, not an official AQI or a safety guarantee."));
}

export function renderStations(data) {
  if (!data.stations.length) {
    replace("#stations", el("p", {}, `${UNAVAILABLE}: no station with PM2.5 or PM10 data in the last 7 days within 25 km.`),
      data.inactive_hidden ? el("p", { class: "muted" }, `${data.inactive_hidden} inactive station(s) hidden.`) : null);
    return;
  }
  const measured = (station, key) => el("div", {},
    value(station[key], "µg/m³"),
    station[`${key}_at`] ? el("div", { class: "muted" }, instant(station[`${key}_at`])) : null,
    station.average_24h?.values[key] !== undefined
      ? el("div", { class: "muted" }, `24 h mean: ${value(station.average_24h.values[key])} (${station.average_24h.hours_used[key]} h)`) : null);
  replace("#stations",
    el("div", { class: "scroll" }, table(["Station", "Distance", "PM2.5", "PM10", "Freshness"],
      data.stations.map((s) => [
        el("div", {}, el("strong", {}, s.name),
          el("div", { class: "muted" }, `${s.provider}${s.is_reference_monitor ? " · reference monitor" : " · sensor"}`),
          el("div", { class: "muted" }, `${s.lat.toFixed(4)}, ${s.lon.toFixed(4)}${s.country ? ` · ${s.country}` : ""}`),
          s.error ? el("div", { class: "inline-error" }, s.error) : null),
        `${s.distance_km} km`, measured(s, "pm2_5"), measured(s, "pm10"), freshnessBadge(s.freshness),
      ]))),
    staleNote(data),
    el("p", { class: "muted" }, `${data.note} Source: ${data.source}. Fetched ${instant(data.fetched_at)}. Distance is from the selected point.`));
}

export function renderHistory(data) {
  $("#history-charts").hidden = !data.daily.length;
  replace("#history-message", staleNote(data));
  replace("#insights", ...data.insights.map((text) => el("li", {}, text)));
  draw("history-chart", "line", data.daily.map((d) => d.date.slice(5)),
    [["PM2.5", data.daily.map((d) => d.pm2_5)], ["PM10", data.daily.map((d) => d.pm10)]]);
  draw("hour-chart", "bar", data.hour_of_day.map((h) => `${String(h.hour).padStart(2, "0")}h`),
    [["PM2.5", data.hour_of_day.map((h) => h.pm2_5)]]);
  replace("#history-table", table(["Date", data.scale === "in" ? SCALE_LABELS.in : `${SCALE_LABELS[data.scale]} (mean of hourly)`, "PM2.5", "PM10"],
    data.daily.map((d) => [d.date, value(d.aqi), value(d.pm2_5), value(d.pm10)])));
}

export function renderComparison(data) {
  replace("#compare", el("div", { class: "scroll" }, table(["Rank", "Place", SCALE_LABELS[data.scale], "PM2.5", "PM10"],
    data.results.map((r, i) => r.error
      ? ["–", r.name, errorBox(`${UNAVAILABLE}: ${r.error}`), "–", "–"]
      : [String(i + 1), r.name, r.aqi ? `${r.aqi.value} · ${r.aqi.label}` : UNAVAILABLE, value(r.pm2_5, "µg/m³"), value(r.pm10, "µg/m³")]))),
    el("p", { class: "muted" }, "Model estimates, cleanest first. Places closer than the model grid can show the same values."));
  const usable = data.results.filter((r) => r.aqi);
  $("#compare-chart-box").hidden = !usable.length;
  if (usable.length) {
    draw("compare-chart", "bar", usable.map((r) => r.name), [[SCALE_LABELS[data.scale], usable.map((r) => r.aqi.value)]], { horizontal: true });
  }
}

export function renderRecorded(snapshots) {
  $("#recorded-card").hidden = !snapshots.length;
  replace("#recorded", table(["Time", "Source", "PM2.5", "PM10", "US AQI", "European AQI"],
    [...snapshots].reverse().map((s) => [
      instant(s.observed_at),
      s.source === "station" ? `Station: ${s.station_name} (${s.distance_km} km)` : "Model estimate",
      value(s.pm2_5), value(s.pm10),
      s.source === "station" ? "not provided" : value(s.us_aqi),
      s.source === "station" ? "not provided" : value(s.eu_aqi),
    ])));
}
