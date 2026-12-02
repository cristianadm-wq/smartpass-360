(() => {
  "use strict";

  const { apiFetch, escapeHtml, formatDate, setButtonLoading, showToast } = window.SmartPass;
  const tabs = document.querySelectorAll("[data-scanner-tab]");
  const cameraPanel = document.querySelector("#camera-panel");
  const manualPanel = document.querySelector("#manual-panel");
  const video = document.querySelector("#camera-video");
  const cameraStage = document.querySelector(".camera-stage");
  const startButton = document.querySelector("#start-camera");
  const stopButton = document.querySelector("#stop-camera");
  const manualForm = document.querySelector("#manual-validation-form");
  const manualCode = document.querySelector("#manual-code");
  const resultBox = document.querySelector("#validation-result");
  const historyBox = document.querySelector("#validation-history");
  let stream = null;
  let detector = null;
  let scanning = false;
  let locked = false;
  const history = [];

  function switchTab(name) {
    tabs.forEach((tab) => tab.classList.toggle("active", tab.dataset.scannerTab === name));
    cameraPanel.classList.toggle("active", name === "camera");
    manualPanel.classList.toggle("active", name === "manual");
    if (name !== "camera") stopCamera();
    if (name === "manual") window.setTimeout(() => manualCode.focus(), 50);
  }

  tabs.forEach((tab) => tab.addEventListener("click", () => switchTab(tab.dataset.scannerTab)));

  function extractToken(value) {
    const text = String(value || "").trim();
    if (!text) return "";
    try {
      const url = new URL(text);
      const match = url.pathname.match(/\/pase\/([^/?#]+)/);
      if (match) return decodeURIComponent(match[1]);
    } catch (_error) {
      // Puede ser token o folio, no necesariamente una URL.
    }
    return text;
  }

  function renderResult(success, data, fallbackCode) {
    const reservation = data.reserva || null;
    resultBox.className = `validation-result ${success ? "accepted" : "rejected"}`;
    resultBox.querySelector(".result-symbol span").textContent = success ? "✓" : "×";
    resultBox.querySelector("h2").textContent = success ? "Acceso autorizado" : "Pase rechazado";
    resultBox.querySelector(":scope > p").textContent = data.mensaje || "Resultado recibido.";
    const details = resultBox.querySelector(".result-details");
    if (reservation) {
      details.classList.remove("hidden");
      resultBox.querySelector("[data-result-folio]").textContent = reservation.folio;
      resultBox.querySelector("[data-result-name]").textContent = reservation.nombre;
      resultBox.querySelector("[data-result-service]").textContent = reservation.servicio_nombre;
      resultBox.querySelector("[data-result-state]").textContent = reservation.estado;
    } else {
      details.classList.add("hidden");
    }

    history.unshift({
      success,
      folio: reservation?.folio || fallbackCode || "Código desconocido",
      service: reservation?.servicio_nombre || data.codigo || "Sin coincidencia",
      time: new Date(),
    });
    history.splice(6);
    renderHistory();
  }

  function renderHistory() {
    if (!history.length) {
      historyBox.innerHTML = `<p class="empty-state">Todavía no hay validaciones.</p>`;
      return;
    }
    historyBox.innerHTML = history.map((item) => `
      <div class="history-item ${item.success ? "accepted" : "rejected"}">
        <div class="history-mark">${item.success ? "✓" : "×"}</div>
        <div><strong>${escapeHtml(item.folio)}</strong><small>${escapeHtml(item.service)}</small></div>
        <span class="history-time">${formatDate(item.time, { dateStyle: "short", timeStyle: "short" }).split(",").pop().trim()}</span>
      </div>
    `).join("");
  }

  async function validateCode(rawCode) {
    const tokenOrFolio = extractToken(rawCode);
    if (!tokenOrFolio || locked) return;
    locked = true;
    resultBox.className = "validation-result idle";
    resultBox.querySelector(".result-symbol span").textContent = "…";
    resultBox.querySelector("h2").textContent = "Consultando MongoDB";
    resultBox.querySelector(":scope > p").textContent = "La API está comprobando existencia, estado y vigencia.";

    try {
      // Los QR usan token. Para la demostración manual también se acepta un folio.
      let token = tokenOrFolio;
      if (tokenOrFolio.toUpperCase().startsWith("SP-")) {
        const lookup = await apiFetch(`/api/reservas/buscar/${encodeURIComponent(tokenOrFolio)}`);
        token = lookup.reserva.token;
      }
      const data = await apiFetch(`/api/reservas/${encodeURIComponent(token)}/validar`, { method: "POST" });
      renderResult(true, data, tokenOrFolio);
      showToast("Acceso autorizado", data.mensaje, "success");
      if (navigator.vibrate) navigator.vibrate(120);
    } catch (error) {
      const data = error.data || { mensaje: error.message, codigo: "ERROR" };
      renderResult(false, data, tokenOrFolio);
      showToast("Pase rechazado", error.message, "error");
      if (navigator.vibrate) navigator.vibrate([100, 60, 100]);
    } finally {
      window.setTimeout(() => { locked = false; }, 1400);
    }
  }

  async function scanLoop() {
    if (!scanning || !detector || video.readyState < 2) {
      if (scanning) requestAnimationFrame(scanLoop);
      return;
    }
    try {
      const codes = await detector.detect(video);
      if (codes.length && !locked) {
        await validateCode(codes[0].rawValue);
      }
    } catch (_error) {
      // Algunos cuadros no contienen un QR; se sigue intentando.
    }
    if (scanning) window.setTimeout(() => requestAnimationFrame(scanLoop), 250);
  }

  async function startCamera() {
    if (!("BarcodeDetector" in window)) {
      showToast("Lector no disponible", "Este navegador no admite BarcodeDetector. Utiliza Token o enlace.", "error");
      switchTab("manual");
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      showToast("Cámara no disponible", "Abre la aplicación desde localhost o un sitio HTTPS.", "error");
      switchTab("manual");
      return;
    }
    setButtonLoading(startButton, true, "Solicitando permiso...");
    try {
      const supported = await BarcodeDetector.getSupportedFormats();
      if (!supported.includes("qr_code")) throw new Error("El navegador no reconoce códigos QR.");
      detector = new BarcodeDetector({ formats: ["qr_code"] });
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
      video.srcObject = stream;
      await video.play();
      scanning = true;
      cameraStage.classList.add("streaming");
      startButton.classList.add("hidden");
      stopButton.classList.remove("hidden");
      scanLoop();
    } catch (error) {
      showToast("No se pudo iniciar la cámara", error.message, "error");
    } finally {
      setButtonLoading(startButton, false);
    }
  }

  function stopCamera() {
    scanning = false;
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    video.srcObject = null;
    cameraStage.classList.remove("streaming");
    startButton.classList.remove("hidden");
    stopButton.classList.add("hidden");
  }

  startButton.addEventListener("click", startCamera);
  stopButton.addEventListener("click", stopCamera);
  manualForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!manualForm.reportValidity()) return;
    await validateCode(manualCode.value);
    manualCode.select();
  });
  document.querySelector("#clear-history").addEventListener("click", () => {
    history.splice(0);
    renderHistory();
  });
  window.addEventListener("beforeunload", stopCamera);
})();
