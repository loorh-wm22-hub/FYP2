document.addEventListener("DOMContentLoaded", () => {
  const dataEl = document.getElementById("bi-chart-data");
  if (!dataEl || typeof Chart === "undefined") {
    return;
  }

  let reportData;
  try {
    reportData = JSON.parse(dataEl.textContent || "{}");
  } catch (err) {
    console.error("Could not parse dashboard chart payload:", err);
    return;
  }

  const monthlyTrends = reportData.monthlyTrends || [];
  const categorySales = reportData.categorySales || [];

  const trendCanvas = document.getElementById("monthlySalesChart");
  if (trendCanvas) {
    new Chart(trendCanvas, {
      type: "bar",
      data: {
        labels: monthlyTrends.map((m) => m.label),
        datasets: [
          {
            label: "Monthly Revenue ($)",
            data: monthlyTrends.map((m) => m.revenue),
            backgroundColor: "#1d4ed8",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: {
          legend: { display: false },
        },
        scales: {
          y: { beginAtZero: true },
        },
      },
    });
  }

  const categoryCanvas = document.getElementById("categoryShareChart");
  if (categoryCanvas) {
    new Chart(categoryCanvas, {
      type: "doughnut",
      data: {
        labels: categorySales.map((c) => c.category),
        datasets: [
          {
            data: categorySales.map((c) => c.revenue),
            backgroundColor: ["#1d4ed8", "#0f766e", "#d97706", "#475569", "#7c3aed"],
          },
        ],
      },
      options: {
        responsive: true,
        plugins: {
          legend: { position: "bottom" },
        },
      },
    });
  }
});
