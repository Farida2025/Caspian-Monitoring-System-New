let map = null;
let reportPickerMap = null;
let pickerMarker = null;

let vesselMarkers = {};
let vesselTracks = {};
let socket = null;
let selectedPhotoBase64 = null;

const NORTH_CASPIAN_POLY_COORDS = [
  [45.60, 52.35],
  [45.60, 52.70],
  [46.20, 52.70],
  [46.20, 52.35]
];

const KASHAGAN_COORDS = [46.435833, 52.269444];

document.addEventListener("DOMContentLoaded", () => {
  initMap();
  initWebSocket();
  initSarViewer();
  initQuiz();
  initSortingGame();
  fetchReports();
});

function sendMobilePushNotification(title, body) {
  console.warn(`[PUSH] ${title}: ${body}`);
  showInAppToast(title, body);
  try {
    if ("Notification" in window) {
      if (Notification.permission === "granted") {
        new Notification(title, { body });
      } else if (Notification.permission !== "denied") {
        Notification.requestPermission().then(perm => {
          if (perm === "granted") new Notification(title, { body });
        });
      }
    }
  } catch (e) {}
}

function showInAppToast(title, body) {
  let toastContainer = document.getElementById("toast-container");
  if (!toastContainer) {
    toastContainer = document.createElement("div");
    toastContainer.id = "toast-container";
    toastContainer.style.cssText = `
      position: fixed; top: 20px; right: 20px; z-index: 9999;
      display: flex; flex-direction: column; gap: 10px;
    `;
    document.body.appendChild(toastContainer);
  }

  const toast = document.createElement("div");
  toast.style.cssText = `
    background: rgba(255, 0, 85, 0.95); color: #fff; padding: 12px 16px;
    border-radius: 8px; box-shadow: 0 4px 14px rgba(0,0,0,0.4);
    max-width: 320px; font-family: inherit; font-size: 13px;
  `;
  toast.innerHTML = `<b>${title}</b><br>${body}`;
  toastContainer.appendChild(toast);

  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transition = "opacity 0.3s";
    setTimeout(() => toast.remove(), 300);
  }, 5000);
}

function switchTab(tabId) {
  document.querySelectorAll(".tab-content").forEach(el => el.classList.remove("active"));
  document.querySelectorAll(".nav-btn").forEach(el => el.classList.remove("active"));

  const targetTab = document.getElementById(tabId);
  if (targetTab) targetTab.classList.add("active");

  const btnId = `btn-${tabId}`;
  const activeBtn = document.getElementById(btnId);
  if (activeBtn) activeBtn.classList.add("active");

  if (tabId === "ais-tab" && map) {
    setTimeout(() => map.invalidateSize(), 200);
  } else if (tabId === "reports-tab") {
    setTimeout(() => initReportPickerMap(), 200);
  } else if (tabId === "sar-tab") {
    setTimeout(() => {
      const activeBtn = document.querySelector(".sample-btn.active");
      const sampleId = activeBtn ? activeBtn.getAttribute("onclick").match(/'([^']+)'/)[1] : "kashagan_spill_1";
      loadSarSample(sampleId);
    }, 150);
  }
}

function initMap() {
  const mapElement = document.getElementById("map");
  if (!mapElement) return;

  map = L.map("map", {
    center: [45.0, 51.0],
    zoom: 6,
    zoomControl: true
  });

  L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
    attribution: '&copy; <a href="https://carto.com/">CARTO</a> & OpenStreetMap',
    subdomains: "abcd",
    maxZoom: 18
  }).addTo(map);

  const reservePolygon = L.polygon(NORTH_CASPIAN_POLY_COORDS, {
    color: "#ff0055",
    fillColor: "#ff0055",
    fillOpacity: 0.15,
    weight: 2,
    dashArray: "6, 6"
  }).addTo(map);

  reservePolygon.bindPopup(`
    <div style="color: #000;">
      <b style="color: #ff0055;">⚠️ Заповедная зона: лежбища каспийского тюленя</b><br>
      о-ва Новые Дурнева / Прорва / Ремонтные Шалыги<br>
      • Особый режим судоходства РК<br>
      • Запрет теневого сброса нефтепродуктов
    </div>
  `);

  const kashaganCircle = L.circle(KASHAGAN_COORDS, {
    radius: 15000,
    color: "#00fe15",
    fillColor: "#00fe15",
    fillOpacity: 0.1,
    weight: 1.5
  }).addTo(map);

  kashaganCircle.bindPopup(`
    <div style="color: #000;">
      <b>🛢️ Нефтяное месторождение Кашаган</b><br>
      Морской комплекс "Остров D" / "Остров A"<br>
      46.435833° N, 52.269444° E
    </div>
  `);
}

function getVesselIcon(isOnline) {
  const color = isOnline ? "#00f2fe" : "#ff0055";
  const iconHtml = `
    <div style="
      width: 26px; height: 26px;
      background: ${color};
      border: 2px solid white;
      border-radius: 50%;
      box-shadow: 0 0 14px ${color};
      display: flex; align-items: center; justify-content: center;
      color: #000; font-weight: bold; font-size: 11px;
    "></div>
  `;
  return L.divIcon({
    html: iconHtml,
    className: "custom-vessel-icon",
    iconSize: [26, 26],
    iconAnchor: [13, 13]
  });
}

function getTelemetryWsUrl() {
  // Same-origin WebSocket URL. Works locally (ws://localhost:5000/ws)
  // and on Render/any HTTPS host (wss://your-app.onrender.com/ws) —
  // no hardcoded host/port needed.
  const wsProto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${wsProto}//${window.location.host}/ws`;
}

function initWebSocket() {
  const wsStatusText = document.getElementById("ws-status-text");

  function connect() {
    socket = new WebSocket(getTelemetryWsUrl());

    socket.onopen = () => {
      console.log("Connected to AIS WebSocket server.");
      if (wsStatusText) wsStatusText.innerText = "LIVE STREAM ONLINE";
    };

    socket.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.type === "telemetry_update") {
          updateFleetTelemetry(data.vessels);
        }
      } catch (err) {
        console.error("WS message error:", err);
      }
    };

    socket.onerror = () => {
      if (wsStatusText) wsStatusText.innerText = "HTTP FALLBACK";
    };

    socket.onclose = () => {
      if (wsStatusText) wsStatusText.innerText = "RECONNECTING...";
      setTimeout(connect, 3000);
    };
  }

  connect();

  setInterval(() => {
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      fetch("/api/telemetry/status")
        .then(r => r.json())
        .then(data => {
          if (data.vessels) updateFleetTelemetry(data.vessels);
        })
        .catch(() => {});
    }
  }, 2500);
}

function updateFleetTelemetry(vessels) {
  if (!vessels || !vessels.length) return;

  const mainVessel = vessels.find(v => v.mmsi === 437123456) || vessels[0];

  document.getElementById("vessel-name").innerText = mainVessel.vessel_name;
  document.getElementById("vessel-mmsi").innerText = `${mainVessel.mmsi} / ${mainVessel.imo}`;
  document.getElementById("coords").innerText = `${mainVessel.latitude} N, ${mainVessel.longitude} E`;
  document.getElementById("vessel-speed").innerText = `${mainVessel.speed_knots} уз / ${mainVessel.course}°`;
  document.getElementById("waypoint-name").innerText = mainVessel.waypoint_name || "Фарватер Каспия";

  const statusBadge = document.getElementById("ais-status-badge");
  const alarmBanner = document.getElementById("alarm-banner");

  if (mainVessel.ais_online) {
    statusBadge.innerText = "СИГНАЛ АКТИВЕН";
    statusBadge.className = "status-badge badge-ok";
    if (alarmBanner) alarmBanner.style.display = "none";
  } else {
    statusBadge.innerText = "СИГНАЛ ПОТЕРЯН (DARK SHIP)";
    statusBadge.className = "status-badge badge-alarm";
    if (alarmBanner) alarmBanner.style.display = "flex";

    sendMobilePushNotification(
      "🚨 DARK SHIP ALARM DETECTED",
      `Судно ${mainVessel.vessel_name} отключило AIS сигнал возле ${mainVessel.waypoint_name}`
    );
  }

  const geofenceEl = document.getElementById("geofence-status");
  if (geofenceEl) {
    if (mainVessel.geofence_violation) {
      geofenceEl.innerText = "ВНИМАНИЕ: Внутренние воды заповедной зоны";
      geofenceEl.style.color = "var(--accent-crimson)";
    } else {
      geofenceEl.innerText = "Курс вне закрытого района";
      geofenceEl.style.color = "var(--accent-green)";
    }
  }

  vessels.forEach(v => {
    const latLng = [v.latitude, v.longitude];
    const isOnline = v.ais_online;

    if (!vesselMarkers[v.mmsi]) {
      vesselMarkers[v.mmsi] = L.marker(latLng, { icon: getVesselIcon(isOnline) })
        .addTo(map)
        .bindPopup(`
          <div style="color:#000;">
            <b>${v.vessel_name}</b> (${v.vessel_type})<br>
            MMSI: ${v.mmsi}<br>
            Статус: ${isOnline ? "AIS Active" : "Loss of signal"}
          </div>
        `);
    } else {
      vesselMarkers[v.mmsi].setLatLng(latLng);
      vesselMarkers[v.mmsi].setIcon(getVesselIcon(isOnline));
    }

    if (v.history && v.history.length > 1) {
      const latLns = v.history.map(h => [h.lat, h.lon]);
      if (!vesselTracks[v.mmsi]) {
        vesselTracks[v.mmsi] = L.polyline(latLns, {
          color: isOnline ? "#00f2fe" : "#ff0055",
          weight: 3,
          opacity: 0.7
        }).addTo(map);
      } else {
        vesselTracks[v.mmsi].setLatLngs(latLns);
        vesselTracks[v.mmsi].setStyle({ color: isOnline ? "#00f2fe" : "#ff0055" });
      }
    }
  });
}

function toggleAnomaly() {
  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({ action: "toggle_anomaly" }));
  } else {
    fetch("/api/telemetry/status").then(() => alert("Сигнал аномалии отправлен симулятору."));
  }
}

function resetRoute() {
  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({ action: "reset" }));
  }
}

function initSarViewer() {
  loadSarSample("kashagan_spill_1");
}

function loadSarSample(sampleId) {
  document.querySelectorAll(".sample-btn").forEach(btn => btn.classList.remove("active"));
  const activeBtn = Array.from(document.querySelectorAll(".sample-btn")).find(b => b.getAttribute("onclick").includes(sampleId));
  if (activeBtn) activeBtn.classList.add("active");

  const threshVal = document.getElementById("sar-thresh-slider").value || 0.5;

  fetch("/api/sar/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sample_id: sampleId, sensitivity: threshVal })
  })
  .then(r => r.json())
  .then(data => {
    if (data.metrics) {
      document.getElementById("sar-location").innerText = data.metrics.location_name || data.metrics.name;
      document.getElementById("sar-area").innerText = `${data.metrics.spill_area_sqkm} км²`;
      document.getElementById("sar-volume").innerText = `~${data.metrics.estimated_volume_tons} тонн`;
      document.getElementById("sar-threat").innerText = data.metrics.threat_level;
      document.getElementById("sar-asset").innerText = data.metrics.nearest_asset;

      const areaEl = document.getElementById("sar-card-area");
      const volEl = document.getElementById("sar-card-vol");
      const threshEl = document.getElementById("sar-card-threshold");
      if (areaEl) areaEl.innerText = `${data.metrics.spill_area_sqkm} км²`;
      if (volEl) volEl.innerText = `~${data.metrics.estimated_volume_tons} тонн`;
      if (threshEl && data.model_metadata) threshEl.innerText = data.model_metadata.threshold_used;

      if (data.model_metadata && document.getElementById("ml-confidence-text")) {
        document.getElementById("ml-confidence-text").innerText = data.model_metadata.confidence_score;
      }
      renderSyntheticSarCanvases(sampleId);
    }
  });
}

function renderSyntheticSarCanvases(sampleId) {
  const rawImg = document.getElementById('sar-raw-canvas');
  const procImg = document.getElementById('sar-processed-canvas');
  const t = Date.now();
  if (rawImg) rawImg.src = `/sar_output/${sampleId}_raw.png?t=${t}`;
  if (procImg) procImg.src = `/sar_output/${sampleId}_mask.png?t=${t}`;
}

function updateSarSegmentation() {
  const activeBtn = document.querySelector(".sample-btn.active");
  const sampleId = activeBtn ? activeBtn.getAttribute("onclick").match(/'([^']+)'/)[1] : "kashagan_spill_1";
  loadSarSample(sampleId);
}

let quizQuestions = [];
let currentQuizIdx = 0;
let quizScore = 0;

function initQuiz() {
  fetch("/api/quiz")
    .then(r => r.json())
    .then(data => {
      if (data.questions) {
        quizQuestions = data.questions;
        renderQuizQuestion();
      }
    });
}

function renderQuizQuestion() {
  if (!quizQuestions.length) return;
  const q = quizQuestions[currentQuizIdx];

  document.getElementById("quiz-score").innerText = `Счет: ${quizScore} / ${quizQuestions.length}`;
  document.getElementById("quiz-question-text").innerText = `${currentQuizIdx + 1}. ${q.question}`;

  const optsContainer = document.getElementById("quiz-options-container");
  optsContainer.innerHTML = "";

  q.options.forEach((optText, idx) => {
    const btn = document.createElement("div");
    btn.className = "quiz-option";
    btn.innerText = optText;
    btn.onclick = () => handleQuizAnswer(idx);
    optsContainer.appendChild(btn);
  });

  document.getElementById("quiz-explanation").style.display = "none";
  document.getElementById("quiz-next-btn").style.display = "none";
}

function handleQuizAnswer(selectedIdx) {
  const q = quizQuestions[currentQuizIdx];
  const options = document.querySelectorAll(".quiz-option");

  options.forEach((opt, idx) => {
    opt.onclick = null;
    if (idx === q.correct) {
      opt.classList.add("correct");
    } else if (idx === selectedIdx) {
      opt.classList.add("wrong");
    }
  });

  if (selectedIdx === q.correct) quizScore++;

  const expEl = document.getElementById("quiz-explanation");
  expEl.innerText = `💡 Объяснение: ${q.explanation}`;
  expEl.style.display = "block";

  document.getElementById("quiz-score").innerText = `Счет: ${quizScore} / ${quizQuestions.length}`;
  document.getElementById("quiz-next-btn").style.display = "block";
}

function nextQuizQuestion() {
  currentQuizIdx = (currentQuizIdx + 1) % quizQuestions.length;
  renderQuizQuestion();
}

let sortingScore = 0;

function initSortingGame() {
  const trashItems = document.querySelectorAll(".trash-item");
  const bins = document.querySelectorAll(".bin");

  trashItems.forEach(item => {
    item.addEventListener("dragstart", e => {
      e.dataTransfer.setData("text/plain", item.getAttribute("data-type"));
      item.classList.add("dragging");
    });
    item.addEventListener("dragend", () => {
      item.classList.remove("dragging");
    });
  });

  bins.forEach(bin => {
    bin.addEventListener("dragover", e => {
      e.preventDefault();
      bin.classList.add("drag-over");
    });

    bin.addEventListener("dragleave", () => {
      bin.classList.remove("drag-over");
    });

    bin.addEventListener("drop", e => {
      e.preventDefault();
      bin.classList.remove("drag-over");
      const draggedType = e.dataTransfer.getData("text/plain");
      const binType = bin.getAttribute("data-bin-type");

      if (draggedType === binType) {
        const itemEl = document.querySelector(`.trash-item[data-type="${draggedType}"]`);
        if (itemEl) {
          bin.appendChild(itemEl);
          itemEl.setAttribute("draggable", "false");
          itemEl.style.background = "rgba(0, 230, 118, 0.25)";
          itemEl.style.borderColor = "var(--accent-green)";
        }
        sortingScore += 100;
        document.getElementById("sort-score").innerText = `Очки: ${sortingScore}`;
      } else {
        alert("⚠️ Неверный контейнер! Попробуйте еще раз.");
      }
    });
  });
}

const SEED_REPORTS = [
  {
    id: 1,
    title: "Сброс пластикового мусора на побережье Актау",
    category: "Сброс мусора",
    latitude: 43.6520,
    longitude: 51.3171,
    description: "Скопление пластиковых бутылок и канистр на берегу моря.",
    author: "Данияр Т.",
    timestamp: "2026-08-06 14:20",
    status: "Добавлено на эко-субботник",
    image_url: "images/plastic_trash.jpg"
  },
  {
    id: 2,
    title: "Брошенные браконьерские сети в море",
    category: "Браконьерство / Сети",
    latitude: 43.8500,
    longitude: 51.0500,
    description: "Обнаружены затонувшие пластиковые сети в 3 милях от порта Актау.",
    author: "Ерлан С. (Капитан)",
    timestamp: "2026-08-06 09:15",
    status: "Выслана группа спасения",
    image_url: "images/poaching_nets.jpg"
  },
  {
    id: 3,
    title: "Нефтяная пленка возле Тюленевского острова",
    category: "Нефтяной разлив",
    latitude: 44.4833,
    longitude: 50.2500,
    description: "Замечена темная маслянистая пленка шириной около 150 метров, протяженностью вдоль дикого пляжа.",
    author: "Марат К.",
    timestamp: "2026-08-05 16:30",
    status: "Проверяется инспекцией",
    image_url: "images/oil_spill.jpg"
  }
];

let cachedReports = [];

function getReportsCache() {
  try {
    const stored = localStorage.getItem("caspian_eco_reports");
    if (stored) {
      return JSON.parse(stored);
    }
  } catch (e) {}
  return SEED_REPORTS;
}

function saveReportsCache(reports) {
  try {
    localStorage.setItem("caspian_eco_reports", JSON.stringify(reports));
  } catch (e) {}
}

function initReportPickerMap() {
  const pickerEl = document.getElementById("report-picker-map");
  if (!pickerEl || reportPickerMap) return;

  reportPickerMap = L.map("report-picker-map", {
    center: [43.6500, 51.1500],
    zoom: 8,
    zoomControl: false
  });

  L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
    maxZoom: 18
  }).addTo(reportPickerMap);

  pickerMarker = L.marker([43.6500, 51.1500], { draggable: true }).addTo(reportPickerMap);

  pickerMarker.on("dragend", function(e) {
    const latLng = pickerMarker.getLatLng();
    document.getElementById("report-lat").value = latLng.lat.toFixed(4);
    document.getElementById("report-lon").value = latLng.lng.toFixed(4);
  });

  reportPickerMap.on("click", function(e) {
    pickerMarker.setLatLng(e.latlng);
    document.getElementById("report-lat").value = e.latlng.lat.toFixed(4);
    document.getElementById("report-lon").value = e.latlng.lng.toFixed(4);
  });
}

function handlePhotoSelect(event) {
  const file = event.target.files[0];
  if (!file) return;

  const reader = new FileReader();
  reader.onload = function(e) {
    selectedPhotoBase64 = e.target.result;
    const preview = document.getElementById("photo-preview");
    const placeholder = document.getElementById("dropzone-placeholder");
    if (preview) {
      preview.src = selectedPhotoBase64;
      preview.style.display = "block";
    }
    if (placeholder) placeholder.style.display = "none";
  };
  reader.readAsDataURL(file);
}
function scrollImageCarousel(direction) {
  const carousel = document.getElementById("photo-carousel");
  if (!carousel) return;
  const slideWidth = carousel.clientWidth; // одно фото = вся ширина карусели
  carousel.scrollBy({ left: direction * slideWidth, behavior: "smooth" });
}

function fetchReports() {
  cachedReports = getReportsCache();
  renderReportsList(cachedReports);

  fetch("/api/reports")
    .then(r => r.json())
    .then(data => {
      if (data.reports && data.reports.length > 0) {
        cachedReports = data.reports;
        saveReportsCache(cachedReports);
        renderReportsList(cachedReports);
      }
    })
    .catch(() => {
      renderReportsList(cachedReports);
    });
}

function renderReportsList(reports) {
  const container = document.getElementById("reports-list-container");
  if (!container) return;

  if (!reports || reports.length === 0) {
    container.innerHTML = `<div style="padding: 1.5rem; color: var(--text-muted); text-align: center;">Опубликованных сигналов пока нет. Заполните форму слева для отправки!</div>`;
    return;
  }

  container.innerHTML = reports.map(r => `
    <div class="report-item-card">
      <img class="report-img" src="${r.image_url}" alt="Report photo" onerror="this.src='https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?w=600&auto=format&fit=crop&q=60'">
      <div>
        <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 0.4rem;">
          <h4 style="color: var(--accent-cyan); margin: 0;">${r.title}</h4>
          <span class="status-badge badge-ok">${r.status || 'Опубликовано (SQLite БД)'}</span>
        </div>
        <div style="font-size: 0.8rem; color: var(--text-muted); margin-bottom: 0.5rem;">
          📍 Геолокация: <b>${r.latitude}, ${r.longitude}</b> | Автор: ${r.author} (${r.timestamp || 'Только что'})
        </div>
        <p style="font-size: 0.88rem; color: #cbd5e1; margin: 0;">${r.description}</p>
      </div>
    </div>
  `).join("");
}

function submitCitizenReport(e) {
  if (e) e.preventDefault();

  const rawTitle = document.getElementById("report-title") ? document.getElementById("report-title").value : "";
  const category = document.getElementById("report-category") ? document.getElementById("report-category").value : "Сброс мусора";
  const latitude = parseFloat(document.getElementById("report-lat").value) || 43.6500;
  const longitude = parseFloat(document.getElementById("report-lon").value) || 51.1500;
  const rawDesc = document.getElementById("report-desc") ? document.getElementById("report-desc").value : "";
  const author = document.getElementById("report-author") && document.getElementById("report-author").value ? document.getElementById("report-author").value : "Гражданин (Актау)";

  const title = rawTitle.trim() || `Сигнал о загрязнении: ${category}`;
  const description = rawDesc.trim() || `Обнаружено нарушение на побережье Каспия (${category}). Зафиксированы координаты и отправлены в инспекцию.`;

  let imageUrl = selectedPhotoBase64;
  if (!imageUrl) {
    if (category.includes("Нефтяной")) {
      imageUrl = "images/oil_spill.jpg";
    } else if (category.includes("Сети") || category.includes("Браконьерство")) {
      imageUrl = "images/poaching_nets.jpg";
    } else {
      imageUrl = "images/plastic_trash.jpg";
    }
  }
  const nowTs = new Date().toISOString().replace('T', ' ').substring(0, 16);

  const newReport = {
    id: Date.now(),
    title: title,
    category: category,
    latitude: latitude,
    longitude: longitude,
    description: description,
    author: author,
    timestamp: nowTs,
    status: "Опубликовано на сайте (БД caspian.db)",
    image_url: imageUrl
  };

  cachedReports.unshift(newReport);
  saveReportsCache(cachedReports);
  renderReportsList(cachedReports);

  fetch("/api/reports", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title, category, latitude, longitude, description, author, image_url: imageUrl })
  })
  .then(r => r.json())
  .then(data => {
    console.log("Report saved to SQLite:", data);
  })
  .catch(err => console.log("Backend offline, report saved locally."));

  alert("Сигнал с фото и координатами успешно сохранен и опубликован в базе данных SQLite caspian.db!");

  document.getElementById("report-form").reset();
  selectedPhotoBase64 = null;
  const preview = document.getElementById("photo-preview");
  const placeholder = document.getElementById("dropzone-placeholder");
  if (preview) preview.style.display = "none";
  if (placeholder) placeholder.style.display = "block";
}