(() => {
  "use strict";

  const stateLabels = {
    ACTIVO: "ACTIVO",
    UTILIZADO: "UTILIZADO",
    VENCIDO: "VENCIDO",
    CANCELADO: "CANCELADO",
  };

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function formatDate(value, options = {}) {
    if (!value) return "-";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "-";
    return new Intl.DateTimeFormat("es-MX", {
      dateStyle: options.dateStyle || "medium",
      timeStyle: options.timeStyle || "short",
    }).format(date);
  }

  function stateClass(state) {
    return {
      ACTIVO: "active",
      UTILIZADO: "used",
      VENCIDO: "expired",
      CANCELADO: "cancelled",
    }[state] || "neutral";
  }

  function badgeHtml(state) {
    return `<span class="status-badge ${stateClass(state)}">${escapeHtml(stateLabels[state] || state)}</span>`;
  }

  async function apiFetch(url, options = {}) {
    const finalOptions = { ...options };
    finalOptions.headers = {
      Accept: "application/json",
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {}),
    };

    let response;
    try {
      response = await fetch(url, finalOptions);
    } catch (_error) {
      const networkError = new Error("No se pudo comunicar con la API. Revisa que Flask siga ejecutándose.");
      networkError.status = 0;
      throw networkError;
    }

    let data = {};
    try {
      data = await response.json();
    } catch (_error) {
      data = { mensaje: "La API devolvió una respuesta que no se pudo leer." };
    }

    if (!response.ok) {
      const error = new Error(data.mensaje || "La operación no pudo completarse.");
      error.status = response.status;
      error.data = data;
      throw error;
    }
    return data;
  }

  function showToast(title, message = "", type = "default", duration = 4800) {
    const region = document.querySelector("#toast-region");
    if (!region) return;
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    const symbol = type === "success" ? "✓" : type === "error" ? "!" : "i";
    toast.innerHTML = `
      <div class="toast-symbol">${symbol}</div>
      <div><strong>${escapeHtml(title)}</strong><span>${escapeHtml(message)}</span></div>
      <button type="button" aria-label="Cerrar">×</button>
    `;
    toast.querySelector("button").addEventListener("click", () => toast.remove());
    region.appendChild(toast);
    window.setTimeout(() => toast.remove(), duration);
  }

  function setButtonLoading(button, loading, text = "Procesando...") {
    if (!button) return;
    if (loading) {
      button.dataset.originalText = button.textContent.trim();
      button.disabled = true;
      button.textContent = text;
    } else {
      button.disabled = false;
      button.textContent = button.dataset.originalText || button.textContent;
    }
  }

  async function updateConnectionStatus() {
    const pill = document.querySelector("#mongo-status");
    if (!pill) return;
    const label = pill.querySelector(".connection-text");
    try {
      const data = await apiFetch("/api/salud");
      pill.className = "connection-pill connected";
      label.textContent = `MongoDB: ${data.base}`;
      pill.title = `Conectado a ${data.base}`;
    } catch (error) {
      pill.className = "connection-pill error";
      label.textContent = "MongoDB sin conexión";
      pill.title = error.message;
    }
  }

  function setupMenu() {
    const button = document.querySelector(".menu-toggle");
    const nav = document.querySelector("#main-nav");
    if (!button || !nav) return;
    button.addEventListener("click", () => {
      const open = nav.classList.toggle("open");
      button.setAttribute("aria-expanded", String(open));
    });
  }

  let installPrompt = null;
  function setupInstallPrompt() {
    const button = document.querySelector("#install-app");
    if (!button) return;
    window.addEventListener("beforeinstallprompt", (event) => {
      event.preventDefault();
      installPrompt = event;
      button.classList.remove("hidden");
    });
    button.addEventListener("click", async () => {
      if (!installPrompt) return;
      installPrompt.prompt();
      await installPrompt.userChoice;
      installPrompt = null;
      button.classList.add("hidden");
    });
    window.addEventListener("appinstalled", () => {
      showToast("Aplicación instalada", "SmartPass ya está disponible desde tu pantalla de inicio.", "success");
    });
  }

  function registerServiceWorker() {
    if (!("serviceWorker" in navigator)) return;
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {
        // La app principal sigue funcionando aunque el navegador no permita PWA.
      });
    });
  }

  window.SmartPass = {
    apiFetch,
    badgeHtml,
    escapeHtml,
    formatDate,
    setButtonLoading,
    showToast,
    stateClass,
  };

  setupMenu();
  setupInstallPrompt();
  registerServiceWorker();
  updateConnectionStatus();
  window.setInterval(updateConnectionStatus, 30000);
})();
