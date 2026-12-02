(() => {
  "use strict";

  const { apiFetch, escapeHtml, setButtonLoading, showToast } = window.SmartPass;
  const grid = document.querySelector("#services-grid");
  const refreshButton = document.querySelector("#refresh-services");
  const dialog = document.querySelector("#reservation-dialog");
  const form = document.querySelector("#reservation-form");
  const closeButton = document.querySelector("[data-close-dialog]");
  const submitButton = document.querySelector("#submit-reservation");
  const serviceIdInput = document.querySelector("#service-id");
  const serviceName = document.querySelector("#dialog-service-name");
  const serviceMeta = document.querySelector("#dialog-service-meta");
  let services = [];

  function renderServices(items) {
    if (!items.length) {
      grid.innerHTML = `<p class="empty-state">No hay experiencias disponibles.</p>`;
      return;
    }
    grid.innerHTML = items.map((service) => {
      const occupied = service.cupo_total - service.disponibles;
      const percentage = Math.min(100, Math.round((occupied / service.cupo_total) * 100));
      const soldOut = service.disponibles <= 0;
      return `
        <article class="service-card ${soldOut ? "sold-out" : ""}" data-color="${escapeHtml(service.color)}">
          <div class="service-icon">${escapeHtml(service.sigla)}</div>
          <span class="service-category">${escapeHtml(service.categoria)}</span>
          <h3>${escapeHtml(service.nombre)}</h3>
          <p>${escapeHtml(service.descripcion)}</p>
          <div class="service-meta"><span>${escapeHtml(service.duracion)}</span><strong>${service.disponibles} de ${service.cupo_total} lugares</strong></div>
          <div class="capacity-bar" aria-label="${percentage}% de ocupación"><span style="width:${percentage}%"></span></div>
          <button class="button" type="button" data-reserve="${escapeHtml(service.id)}" ${soldOut ? "disabled" : ""}>
            ${soldOut ? "Sin cupo" : "Reservar ahora"}
          </button>
        </article>
      `;
    }).join("");
  }

  async function loadServices(showMessage = false) {
    if (refreshButton) setButtonLoading(refreshButton, true, "↻");
    try {
      const data = await apiFetch("/api/servicios");
      services = data.servicios;
      renderServices(services);
      if (showMessage) showToast("Cupos actualizados", "La información se consultó nuevamente en MongoDB.", "success");
    } catch (error) {
      grid.innerHTML = `<div class="setup-error">${escapeHtml(error.message)}</div>`;
      showToast("No se cargaron los servicios", error.message, "error");
    } finally {
      if (refreshButton) setButtonLoading(refreshButton, false);
    }
  }

  function openDialog(id) {
    const selected = services.find((service) => service.id === id);
    if (!selected) return;
    serviceIdInput.value = selected.id;
    serviceName.textContent = selected.nombre;
    serviceMeta.textContent = `${selected.categoria} · ${selected.duracion} · ${selected.disponibles} lugares disponibles`;
    dialog.showModal();
    window.setTimeout(() => document.querySelector("#customer-name").focus(), 50);
  }

  grid.addEventListener("click", (event) => {
    const button = event.target.closest("[data-reserve]");
    if (button) openDialog(button.dataset.reserve);
  });

  refreshButton?.addEventListener("click", () => loadServices(true));
  closeButton?.addEventListener("click", () => dialog.close());
  dialog?.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });

  form?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    const body = {
      servicio_id: serviceIdInput.value,
      nombre: document.querySelector("#customer-name").value.trim(),
      correo: document.querySelector("#customer-email").value.trim(),
      cantidad: Number(document.querySelector("#reservation-quantity").value),
    };
    setButtonLoading(submitButton, true, "Creando pase...");
    try {
      const data = await apiFetch("/api/reservas", { method: "POST", body: JSON.stringify(body) });
      localStorage.setItem("smartpass:lastToken", data.reserva.token);
      showToast("Reservación creada", data.mensaje, "success", 2200);
      window.setTimeout(() => { window.location.href = data.reserva.pase_url; }, 500);
    } catch (error) {
      showToast("No se creó la reservación", error.message, "error");
      if (error.status === 409) await loadServices();
    } finally {
      setButtonLoading(submitButton, false);
    }
  });

  loadServices();
})();
