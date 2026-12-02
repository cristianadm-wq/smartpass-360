(() => {
  "use strict";

  const { apiFetch, formatDate, setButtonLoading, showToast, stateClass } = window.SmartPass;
  const page = document.querySelector(".pass-page");
  if (!page) return;
  const token = page.dataset.token;
  const card = document.querySelector("#pass-card");
  const cancelButton = document.querySelector("#cancel-pass");
  let reservation = null;
  let countdownTimer = null;

  function setText(selector, value) {
    const element = document.querySelector(selector);
    if (element) element.textContent = value;
  }

  function render(data) {
    reservation = data;
    card.classList.remove("loading");
    setText("#pass-service", data.servicio_nombre);
    setText("#pass-category", data.servicio_categoria);
    setText("#pass-name", data.nombre);
    setText("#pass-quantity", `${data.cantidad}`);
    setText("#pass-folio", data.folio);
    setText("#pass-created", formatDate(data.creado_en, { dateStyle: "short" }));
    const status = document.querySelector("#pass-status");
    status.textContent = data.estado;
    status.className = `status-badge ${stateClass(data.estado)}`;
    const qr = document.querySelector("#pass-qr");
    qr.src = data.qr_url;
    qr.onload = () => document.querySelector("#qr-placeholder")?.remove();
    document.querySelector("#download-qr").href = data.qr_url;

    const cancellable = data.estado === "ACTIVO";
    cancelButton.disabled = !cancellable;
    cancelButton.textContent = cancellable ? "Cancelar reservación" : `No se puede cancelar: ${data.estado}`;
    updateCountdown();
  }

  function updateCountdown() {
    window.clearInterval(countdownTimer);
    const countdown = document.querySelector("#pass-countdown");
    const box = document.querySelector("#countdown-box");
    if (!reservation || reservation.estado !== "ACTIVO") {
      countdown.textContent = reservation?.estado || "-";
      box.classList.add("closed");
      return;
    }
    box.classList.remove("closed");
    const tick = async () => {
      const remaining = new Date(reservation.vence_en).getTime() - Date.now();
      if (remaining <= 0) {
        countdown.textContent = "00:00";
        window.clearInterval(countdownTimer);
        await loadPass();
        return;
      }
      const totalSeconds = Math.floor(remaining / 1000);
      const minutes = String(Math.floor(totalSeconds / 60)).padStart(2, "0");
      const seconds = String(totalSeconds % 60).padStart(2, "0");
      countdown.textContent = `${minutes}:${seconds}`;
    };
    tick();
    countdownTimer = window.setInterval(tick, 1000);
  }

  async function loadPass() {
    try {
      const data = await apiFetch(`/api/reservas/${encodeURIComponent(token)}`);
      render(data.reserva);
    } catch (error) {
      card.classList.remove("loading");
      card.innerHTML = `<div class="pass-card-main"><h2>No encontramos el pase</h2><p class="muted">${window.SmartPass.escapeHtml(error.message)}</p></div>`;
      showToast("Pase no disponible", error.message, "error");
    }
  }

  async function sharePass() {
    if (!reservation) return;
    const payload = {
      title: `Pase ${reservation.folio}`,
      text: `${reservation.servicio_nombre} - ${reservation.folio}`,
      url: reservation.pase_url,
    };
    if (navigator.share) {
      try { await navigator.share(payload); } catch (_error) { /* El usuario canceló. */ }
    } else {
      await navigator.clipboard.writeText(reservation.pase_url);
      showToast("Enlace copiado", "Pégalo en el mensaje que quieras enviar.", "success");
    }
  }

  document.querySelector("#share-pass")?.addEventListener("click", sharePass);
  document.querySelector("[data-share-pass]")?.addEventListener("click", sharePass);
  cancelButton?.addEventListener("click", async () => {
    if (!reservation || reservation.estado !== "ACTIVO") return;
    if (!window.confirm("¿Cancelar esta reservación y liberar sus lugares?")) return;
    setButtonLoading(cancelButton, true, "Cancelando...");
    try {
      const data = await apiFetch(`/api/reservas/${encodeURIComponent(token)}/cancelar`, { method: "POST" });
      render(data.reserva);
      showToast("Reservación cancelada", data.mensaje, "success");
    } catch (error) {
      showToast("No se pudo cancelar", error.message, "error");
    } finally {
      setButtonLoading(cancelButton, false);
    }
  });

  loadPass();
})();
