// Panneau lan-monitor, appelle l'API REST et dessine la page.
// Tout le texte venant du reseau (noms d'hote, etc.) passe par textContent, jamais par innerHTML,
// car ces valeurs peuvent etre controlees par un autre appareil du reseau.

import { translations, DEFAULT_LANG } from "./lang.js";

const POLL_IDLE_MS = 5000;
const POLL_SCAN_MS = 1500;
// nombre d'alertes affichees, le reste est resume par un compteur
const ALERTS_SHOWN = 20;
const LANG_STORAGE_KEY = "lanMonitorLang";
const LOCALES = { fr: "fr-CA", en: "en-CA", es: "es" };

const state = {
  lang: loadLang(),
  network: null,
  devices: [],
  alerts: [],
  alertCount: 0,
  status: null,
  wasScanning: false,
  selectedId: null,
  detail: null,
  scanMessageKey: null
};

const dom = {
  langSelect: document.getElementById("langSelect"),
  scanButton: document.getElementById("scanButton"),
  demoBadge: document.getElementById("demoBadge"),
  networkInfo: document.getElementById("networkInfo"),
  scanMessage: document.getElementById("scanMessage"),
  errorMessage: document.getElementById("errorMessage"),
  cardDevices: document.getElementById("cardDevices"),
  cardOnline: document.getElementById("cardOnline"),
  cardAlerts: document.getElementById("cardAlerts"),
  cardLastScan: document.getElementById("cardLastScan"),
  ackAllButton: document.getElementById("ackAllButton"),
  alertList: document.getElementById("alertList"),
  deviceBody: document.getElementById("deviceBody"),
  noDevices: document.getElementById("noDevices"),
  detailPanel: document.getElementById("detailPanel"),
  detailTitle: document.getElementById("detailTitle"),
  detailClose: document.getElementById("detailClose"),
  detailFields: document.getElementById("detailFields"),
  labelForm: document.getElementById("labelForm"),
  labelInput: document.getElementById("labelInput"),
  portBody: document.getElementById("portBody"),
  noPorts: document.getElementById("noPorts")
};

// ---------- Langue ----------

function loadLang() {
  try {
    const saved = localStorage.getItem(LANG_STORAGE_KEY);
    if (saved && translations[saved]) {
      return saved;
    }
  } catch (error) {
    // localStorage indisponible, on garde la langue par defaut
  }
  return DEFAULT_LANG;
}

function t(key, params = {}) {
  let text = translations[state.lang][key] ?? key;
  for (const [name, value] of Object.entries(params)) {
    text = text.replaceAll(`{${name}}`, String(value));
  }
  return text;
}

function formatDate(isoText) {
  if (!isoText) {
    return t("never");
  }
  // dateStyle et timeStyle courts, sinon le francais canadien ecrit "10 h 33 min 30 s"
  return new Date(isoText).toLocaleString(LOCALES[state.lang], { dateStyle: "short", timeStyle: "short" });
}

function applyStaticTexts() {
  document.documentElement.lang = state.lang;
  for (const element of document.querySelectorAll("[data-i18n]")) {
    element.textContent = t(element.dataset.i18n);
  }
}

// ---------- API ----------

async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options
  });
  if (!response.ok) {
    const error = new Error(`HTTP ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return response.json();
}

// ---------- Rendu ----------

function makeElement(tag, text = "", className = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) {
    element.className = className;
  }
  return element;
}

function deviceName(device) {
  return device.label || device.hostname || t("unknown");
}

function renderNetwork() {
  const network = state.network;
  if (!network) {
    dom.networkInfo.textContent = "";
    return;
  }
  dom.demoBadge.hidden = !network.demo;
  if (network.cidr === null) {
    dom.networkInfo.textContent = t("scanNetworkError");
    return;
  }
  const schedule = network.scanIntervalMinutes > 0
    ? t("scheduleOn", { minutes: network.scanIntervalMinutes })
    : t("scheduleOff");
  const host = network.hostIp ? `, ${t("hostLabel")} ${network.hostIp}` : "";
  dom.networkInfo.textContent = `${t("networkLabel")} ${network.cidr}${host}, ${schedule}`;
}

function renderSummary() {
  const onlineCount = state.devices.filter((device) => device.online).length;
  dom.cardDevices.textContent = String(state.devices.length);
  dom.cardOnline.textContent = String(onlineCount);
  dom.cardAlerts.textContent = String(state.alertCount);
  const lastScan = state.status ? state.status.lastScan : null;
  dom.cardLastScan.textContent = lastScan && lastScan.finishedAt
    ? formatDate(lastScan.finishedAt)
    : t("never");
}

function alertText(alert) {
  const name = alert.deviceName || t("unknown");
  if (alert.kind === "newPort") {
    return t("alertNewPort", { port: alert.detail, name, ip: alert.deviceIp });
  }
  return t("alertNewDevice", { name, ip: alert.deviceIp });
}

function renderAlerts() {
  dom.alertList.replaceChildren();
  dom.ackAllButton.hidden = state.alertCount === 0;
  if (state.alertCount === 0) {
    const item = makeElement("li", t("noAlerts"), "info");
    dom.alertList.append(item);
    return;
  }
  for (const alert of state.alerts) {
    const item = makeElement("li", "", "alertItem");
    const textBlock = makeElement("div");
    textBlock.append(makeElement("div", alertText(alert)));
    textBlock.append(makeElement("div", formatDate(alert.createdAt), "alertDate"));
    const button = makeElement("button", t("ack"), "secondary");
    button.type = "button";
    button.addEventListener("click", () => acknowledgeAlert(alert.id));
    item.append(textBlock, button);
    dom.alertList.append(item);
  }
  if (state.alertCount > state.alerts.length) {
    const note = t("alertsMore", { shown: state.alerts.length, total: state.alertCount });
    dom.alertList.append(makeElement("li", note, "info"));
  }
}

function renderDevices() {
  dom.deviceBody.replaceChildren();
  dom.noDevices.hidden = state.devices.length !== 0;
  for (const device of state.devices) {
    const row = document.createElement("tr");

    const nameCell = document.createElement("td");
    const nameButton = makeElement("button", deviceName(device), "nameButton");
    nameButton.type = "button";
    nameButton.addEventListener("click", () => openDetail(device.id));
    nameCell.append(nameButton);

    const statusCell = makeElement(
      "td",
      device.online ? t("online") : t("offline"),
      device.online ? "statusOnline" : "statusOffline"
    );

    row.append(
      nameCell,
      makeElement("td", device.ip),
      makeElement("td", device.mac || "-"),
      statusCell,
      makeElement("td", String(device.openPortCount)),
      makeElement("td", formatDate(device.lastSeen))
    );
    dom.deviceBody.append(row);
  }
}

function renderDetail() {
  const device = state.detail;
  dom.detailPanel.hidden = device === null;
  if (device === null) {
    return;
  }
  dom.detailTitle.textContent = deviceName(device);

  dom.detailFields.replaceChildren();
  const fields = [
    ["fieldIp", device.ip],
    ["fieldMac", device.mac || "-"],
    ["fieldHostname", device.hostname || "-"],
    ["fieldFirstSeen", formatDate(device.firstSeen)],
    ["fieldLastSeen", formatDate(device.lastSeen)]
  ];
  for (const [labelKey, value] of fields) {
    dom.detailFields.append(makeElement("dt", t(labelKey)), makeElement("dd", value));
  }

  dom.labelInput.value = device.label || "";

  dom.portBody.replaceChildren();
  dom.noPorts.hidden = device.ports.length !== 0;
  for (const port of device.ports) {
    const row = document.createElement("tr");
    row.append(
      makeElement("td", String(port.port)),
      makeElement("td", port.service),
      makeElement("td", port.isOpen ? t("open") : t("closed")),
      makeElement("td", formatDate(port.firstSeen))
    );
    dom.portBody.append(row);
  }
}

function renderScanState() {
  const scanning = state.status ? state.status.running : false;
  dom.scanButton.disabled = scanning;
  if (scanning) {
    dom.scanMessage.textContent = t("scanning");
  } else if (state.scanMessageKey) {
    dom.scanMessage.textContent = t(state.scanMessageKey);
  } else {
    dom.scanMessage.textContent = "";
  }
}

function renderAll() {
  applyStaticTexts();
  renderNetwork();
  renderSummary();
  renderAlerts();
  renderDevices();
  renderDetail();
  renderScanState();
}

// ---------- Actions ----------

function showError(key) {
  dom.errorMessage.hidden = key === null;
  dom.errorMessage.textContent = key === null ? "" : t(key);
}

async function openDetail(deviceId) {
  try {
    state.selectedId = deviceId;
    state.detail = await api(`/devices/${deviceId}`);
    renderDetail();
    dom.detailPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (error) {
    showError("loadError");
  }
}

function closeDetail() {
  state.selectedId = null;
  state.detail = null;
  renderDetail();
}

async function saveLabel(event) {
  event.preventDefault();
  if (state.selectedId === null) {
    return;
  }
  try {
    state.detail = await api(`/devices/${state.selectedId}`, {
      method: "PATCH",
      body: JSON.stringify({ label: dom.labelInput.value })
    });
    await refresh();
  } catch (error) {
    showError("loadError");
  }
}

async function acknowledgeAlert(alertId) {
  try {
    await api(`/alerts/${alertId}/acknowledge`, { method: "POST" });
    await refresh();
  } catch (error) {
    showError("loadError");
  }
}

async function acknowledgeAll() {
  try {
    await api("/alerts/acknowledge-all", { method: "POST" });
    await refresh();
  } catch (error) {
    showError("loadError");
  }
}

async function startScan() {
  state.scanMessageKey = null;
  try {
    await api("/scans", { method: "POST" });
  } catch (error) {
    if (error.status === 409) {
      state.scanMessageKey = "scanBusy";
    } else if (error.status === 503) {
      state.scanMessageKey = "scanNetworkError";
    } else {
      showError("loadError");
    }
  }
  await refresh();
}

// ---------- Boucle de mise a jour ----------

let pollTimer = null;

async function refresh() {
  clearTimeout(pollTimer);
  try {
    const [network, devices, alerts, alertCount, status] = await Promise.all([
      api("/network"),
      api("/devices"),
      api(`/alerts?unacknowledged=true&limit=${ALERTS_SHOWN}`),
      api("/alerts/count"),
      api("/scans/status")
    ]);
    state.network = network;
    state.devices = devices;
    state.alerts = alerts;
    state.alertCount = alertCount.unacknowledged;
    state.status = status;

    // fin de scan detectee, on affiche le resultat
    if (state.wasScanning && !status.running) {
      const failed = status.lastScan && status.lastScan.status === "error";
      state.scanMessageKey = failed ? "scanError" : "scanDone";
    }
    state.wasScanning = status.running;

    showError(null);
    renderAll();
  } catch (error) {
    showError("loadError");
  }
  const delay = state.status && state.status.running ? POLL_SCAN_MS : POLL_IDLE_MS;
  pollTimer = setTimeout(refresh, delay);
}

// ---------- Demarrage ----------

dom.langSelect.value = state.lang;
dom.langSelect.addEventListener("change", () => {
  state.lang = dom.langSelect.value;
  try {
    localStorage.setItem(LANG_STORAGE_KEY, state.lang);
  } catch (error) {
    // localStorage indisponible, la langue ne sera pas retenue
  }
  renderAll();
});
dom.scanButton.addEventListener("click", startScan);
dom.ackAllButton.addEventListener("click", acknowledgeAll);
dom.detailClose.addEventListener("click", closeDetail);
dom.labelForm.addEventListener("submit", saveLabel);

applyStaticTexts();
refresh();
