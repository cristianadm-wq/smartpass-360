(() => {
  "use strict";

  const { apiFetch, badgeHtml, escapeHtml, formatDate, setButtonLoading, showToast } = window.SmartPass;
  const refreshButton = document.querySelector("#refresh-dashboard");
  const sampleButton = document.querySelector("#load-samples");
  const resetButton = document.querySelector("#reset-demo");
  let autoRefresh = null;

  function animateMetric(key, value) {
    const element = document.querySelector(`[data-metric="${key}"]`);
    if (!element) return;
    const start = Number(element.textContent) || 0;
    const duration = 420;
    const started = performance.now();
    const step = (time) => {
      const progress = Math.min(1, (time - started) / duration);
      element.textContent = String(Math.round(start + (value - start) * progress));
      if (progress < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  function renderPopular(items) {
    const chart = document.querySelector("#popular-chart");
    if (!items.length) {
      chart.innerHTML = `<p class="empty-state">Crea reservaciones para ver la gráfica.</p>`;
      return;
    }
    const max = Math.max(...items.map((item) => item.personas), 1);
    chart.innerHTML = items.map((item) => `
      <div class="bar-row">
        <span title="${escapeHtml(item.nombre)}">${escapeHtml(item.nombre)}</span>
        <div class="bar-track"><div class="bar-fill" style="width:${Math.max(4, Math.round((item.personas / max) * 100))}%"></div></div>
        <strong class="bar-value">${item.personas}</strong>
      </div>
    `).join("");
  }

  function renderCapacity(items) {
    const list = document.querySelector("#capacity-list");
    list.innerHTML = items.map((item) => {
      const percentage = Math.round((item.disponibles / item.cupo_total) * 100);
      return `
        <div class="capacity-item">
          <div class="capacity-top"><strong>${escapeHtml(item.nombre)}</strong><span>${item.disponibles}/${item.cupo_total}</span></div>
          <div class="capacity-track"><span style="width:${percentage}%"></span></div>
        </div>
      `;
    }).join("");
  }

  function renderRecent(items) {
    const table = document.querySelector("#recent-table");
    if (!items.length) {
      table.innerHTML = `<tr><td colspan="6" class="empty-cell">Todavía no hay reservaciones.</td></tr>`;
      return;
    }
    table.innerHTML = items.map((item) => `
      <tr>
        <td>${escapeHtml(item.folio)}</td>
        <td>${escapeHtml(item.nombre)}</td>
        <td>${escapeHtml(item.servicio_nombre)}</td>
        <td>${item.cantidad}</td>
        <td>${badgeHtml(item.estado)}</td>
        <td>${escapeHtml(formatDate(item.actualizado_en, { dateStyle: "short", timeStyle: "short" }))}</td>
      </tr>
    `).join("");
  }

  async function loadDashboard(showMessage = false) {
    setButtonLoading(refreshButton, true, "Actualizando...");
    try {
      const data = await apiFetch("/api/estadisticas");
      animateMetric("total", data.resumen.total);
      animateMetric("activos", data.resumen.activos);
      animateMetric("utilizados", data.resumen.utilizados);
      animateMetric("cerrados", data.resumen.vencidos + data.resumen.cancelados);
      renderPopular(data.populares);
      renderCapacity(data.servicios);
      renderRecent(data.recientes);
      document.querySelector("#dashboard-updated").textContent = `Actualizado ${formatDate(data.actualizado_en, { dateStyle: "short", timeStyle: "short" })}`;
      if (showMessage) showToast("Tablero actualizado", "Los datos se consultaron desde MongoDB.", "success");
    } catch (error) {
      showToast("No se pudo actualizar", error.message, "error");
    } finally {
      setButtonLoading(refreshButton, false);
    }
  }

  refreshButton.addEventListener("click", () => loadDashboard(true));
  sampleButton?.addEventListener("click", async () => {
    setButtonLoading(sampleButton, true, "Cargando...");
    try {
      const data = await apiFetch("/api/demo/cargar-ejemplos", { method: "POST" });
      showToast("Datos listos", data.mensaje, "success");
      await loadDashboard();
    } catch (error) {
      showToast("No se cargaron los ejemplos", error.message, "error");
    } finally {
      setButtonLoading(sampleButton, false);
    }
  });
  resetButton?.addEventListener("click", async () => {
    if (!window.confirm("Se eliminarán todas las reservaciones de la base de demostración. ¿Continuar?")) return;
    setButtonLoading(resetButton, true, "Reiniciando...");
    try {
      const data = await apiFetch("/api/demo/reiniciar", { method: "POST" });
      showToast("Demostración reiniciada", data.mensaje, "success");
      await loadDashboard();
    } catch (error) {
      showToast("No se pudo reiniciar", error.message, "error");
    } finally {
      setButtonLoading(resetButton, false);
    }
  });

  loadDashboard();
  autoRefresh = window.setInterval(loadDashboard, 15000);
  window.addEventListener("beforeunload", () => window.clearInterval(autoRefresh));
})();
