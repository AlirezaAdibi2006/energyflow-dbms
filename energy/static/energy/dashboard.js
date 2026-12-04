'use strict';

async function drawEnergyCharts() {
  const root = document.getElementById('charts');
  if (!root) return;
  const status = document.getElementById('chart-status');
  const number = new Intl.NumberFormat('fa-IR', {maximumFractionDigits: 2});
  const period = new Intl.DateTimeFormat('fa-IR-u-ca-gregory', {
    timeZone: 'UTC', year: 'numeric', month: '2-digit', day: '2-digit',
  });
  try {
    const response = await fetch(root.dataset.url, {headers: {'Accept': 'application/json'}});
    if (!response.ok || response.redirected) throw new Error('Charts unavailable');
    const {series} = await response.json();
    if (!series.length) {
      status.textContent = 'برای این بازه دادهٔ تاریخی پیدا نشد.';
      return;
    }
    await document.fonts.load('16px Vazirmatn');
    Chart.defaults.font.family = 'Vazirmatn, Tahoma, sans-serif';
    Chart.defaults.color = '#b0c2d7';
    Chart.defaults.borderColor = '#2b4057';
    const labels = series.map(row => period.format(new Date(`${row.period}T00:00:00Z`)));
    function chart(id, type, unit, metrics) {
      const canvas = document.getElementById(id);
      canvas.closest('article').hidden = false;
      new Chart(canvas, {
        type,
        data: {labels, datasets: metrics.map(([key, label, color]) => ({
          label, data: series.map(row => row[key]), borderColor: color, backgroundColor: color,
          pointRadius: series.length < 40 ? 3 : 0, pointHoverRadius: 5, spanGaps: false,
        }))},
        options: {
          responsive: true, maintainAspectRatio: false, animation: false,
          interaction: {mode: 'index', intersect: false},
          plugins: {
            legend: {display: metrics.length > 1, rtl: true},
            tooltip: {rtl: true, callbacks: {label: context => `${context.dataset.label}: ${number.format(context.parsed.y)} ${unit}`}},
          },
          scales: {
            x: {ticks: {maxTicksLimit: 8, maxRotation: 0}},
            y: {title: {display: true, text: unit}, ticks: {callback: value => number.format(value)}},
          },
        },
      });
    }
    chart('load-chart', 'line', 'گیگاوات‌ساعت', [['load_gwh', 'مصرف', '#83c7ff']]);
    chart('generation-chart', 'bar', 'گیگاوات‌ساعت', [['solar_gwh', 'خورشیدی', '#ffcb73'], ['wind_gwh', 'بادی خشکی', '#68e0bc']]);
    chart('share-chart', 'line', 'درصد', [['renewable_pct', 'سهم خورشید و باد خشکی', '#68e0bc']]);
    chart('price-chart', 'line', 'یورو/مگاوات‌ساعت', [['avg_price', 'میانگین قیمت روزپیش', '#cab6ff']]);
    status.hidden = true;
  } catch (error) {
    status.textContent = 'نمودارها بارگذاری نشدند. صفحه را دوباره بارگذاری کنید.';
  }
}

drawEnergyCharts();
