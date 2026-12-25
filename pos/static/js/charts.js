// ກຣາຟແທ່ງໃຊ້ຮ່ວມກັນ (dashboard, ລາຍງານລາຍປີ). ສີມາຈາກ style.css
const cssVar = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const shortKip = v => v >= 1e6 ? (v / 1e6).toLocaleString('en', { maximumFractionDigits: 1 }) + ' ລ້ານ' : v.toLocaleString('en');

function barOptions() {
  return {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: 'index', intersect: false },
    plugins: {
      legend: { display: false },
      tooltip: { displayColors: false, callbacks: { label: c => c.parsed.y.toLocaleString('en') + ' ກີບ' } }
    },
    scales: {
      x: { grid: { display: false }, border: { display: false } },
      y: { beginAtZero: true, border: { display: false }, ticks: { maxTicksLimit: 5, callback: shortKip } }
    }
  };
}

function paintChart(chart) {
  const o = chart.options, muted = cssVar('--muted');
  chart.data.datasets[0].backgroundColor = cssVar('--chart-1');
  for (const s of [o.scales.x, o.scales.y]) s.ticks = { ...s.ticks, color: muted, font: { family: 'Noto Sans Lao', size: 13 } };
  o.scales.y.grid = { color: cssVar('--chart-grid') };
  o.plugins.tooltip.titleFont = o.plugins.tooltip.bodyFont = { family: 'Noto Sans Lao', size: 13 };
  chart.update('none');
  document.fonts.load('13px "Noto Sans Lao"', 'ກີບ').then(() => chart.update('none'));
}
