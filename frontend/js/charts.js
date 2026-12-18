/** Chart.js wrappers. Every chart also has a table or text alternative on the page. */
const charts = new Map();

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export function draw(id, type, labels, series, { horizontal = false } = {}) {
  charts.get(id)?.destroy();
  if (!window.Chart) return; // tables still work if the library failed to load
  const colours = [css("--series-1"), css("--series-2")];
  const grid = { color: css("--line") };
  const ticks = { color: css("--muted"), maxRotation: 0, autoSkipPadding: 16 };
  charts.set(id, new window.Chart(document.getElementById(id), {
    type,
    data: {
      labels,
      datasets: series.map(([label, data], i) => ({
        label, data, borderColor: colours[i], backgroundColor: colours[i],
        borderWidth: type === "line" ? 2 : 0, pointRadius: 0, pointHitRadius: 10,
        borderRadius: 4, maxBarThickness: 32, spanGaps: false,
      })),
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      indexAxis: horizontal ? "y" : "x",
      interaction: { mode: "index", intersect: false, axis: horizontal ? "y" : "x" },
      plugins: { legend: { display: series.length > 1, labels: { color: css("--ink"), boxWidth: 12 } } },
      scales: {
        x: { grid, ticks, beginAtZero: horizontal },
        y: { grid, ticks: { color: css("--muted") }, beginAtZero: type === "bar" && !horizontal },
      },
    },
  }));
}
