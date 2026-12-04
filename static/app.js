const FIELD_L = 16.5;
const FIELD_W = 8.2;

let currentTelemetry = null;
let activeFieldLayer = "live";
let selectedRobotSlot = null;
let selectedStartSlot = 1;
let startingPositions = {
  1: { x: 2.2, y: 2.0 },
  2: { x: 2.2, y: 4.1 },
  3: { x: 2.2, y: 6.2 },
  4: { x: 14.3, y: 2.0 },
  5: { x: 14.3, y: 4.1 },
  6: { x: 14.3, y: 6.2 },
};
let latestStrategyOverlays = [];
let latestStrategyPaths = [];
let inspectedMatchData = null;

// Navigation
function switchPage(pageId) {
  document
    .querySelectorAll(".page")
    .forEach((p) => p.classList.remove("active"));
  document
    .querySelectorAll(".nav-btn")
    .forEach((b) => b.classList.remove("active"));
  const target = document.getElementById(`page-${pageId}`);
  const btn = document.querySelector(`.nav-btn[data-page="${pageId}"]`);
  if (target) target.classList.add("active");
  if (btn) btn.classList.add("active");

  if (pageId === "dashboard") loadDashboard();
  if (pageId === "live") renderLiveField();
  if (pageId === "strategy") renderStrategyField();
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchPage(btn.dataset.page));
});
document.querySelectorAll("[data-nav-target]").forEach((el) => {
  el.addEventListener("click", () => switchPage(el.dataset.navTarget));
});

// Status & Hardware Mode
async function refreshSystemStatus() {
  try {
    const res = await fetch("/api/status");
    const data = await res.json();
    const eng = data.engine;
    document.getElementById("sidebarSeason").textContent = eng.season;
    document.getElementById("heroSeason").textContent = eng.season;
    document.getElementById("engineStatusText").textContent = eng.hardware;
    document.getElementById("homeHardwareVal").textContent = eng.hardware;
    document.getElementById("homeCalibVal").textContent = eng.calibrated
      ? "Calibrated"
      : "Default Grid";
    document.getElementById("perfSelect").value = eng.performance_mode;
  } catch (err) {
    console.error("Status error", err);
  }
}

document.getElementById("perfSelect").addEventListener("change", async (e) => {
  await fetch(
    `/api/settings/performance?mode=${encodeURIComponent(e.target.value)}`,
    { method: "POST" },
  );
  refreshSystemStatus();
});

// WebSocket Connection
function connectWebSocket() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/live`);
  const wsDot = document.getElementById("wsDot");
  const wsText = document.getElementById("wsStatusText");

  ws.onopen = () => {
    wsDot.classList.add("ok");
    wsText.textContent = "Local Backend Online";
  };

  ws.onclose = () => {
    wsDot.classList.remove("ok");
    wsText.textContent = "Reconnecting...";
    setTimeout(connectWebSocket, 2000);
  };

  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "telemetry") {
      currentTelemetry = msg;
      updateLiveWorkstation(msg);
    }
  };
}

// Draw Base 2D FRC Field
function drawBaseField(canvas) {
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  const grad = ctx.createLinearGradient(0, 0, w, 0);
  grad.addColorStop(0, "#0A235A");
  grad.addColorStop(0.5, "#0B1D47");
  grad.addColorStop(1, "#3A1328");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, w, h);

  ctx.strokeStyle = "rgba(255,255,255,0.08)";
  ctx.lineWidth = 1;
  for (let mx = 1.5; mx < FIELD_L; mx += 1.5) {
    const px = (mx / FIELD_L) * w;
    ctx.beginPath();
    ctx.moveTo(px, 0);
    ctx.lineTo(px, h);
    ctx.stroke();
  }
  for (let my = 1.64; my < FIELD_W; my += 1.64) {
    const py = (my / FIELD_W) * h;
    ctx.beginPath();
    ctx.moveTo(0, py);
    ctx.lineTo(w, py);
    ctx.stroke();
  }

  ctx.strokeStyle = "rgba(212, 175, 55, 0.55)";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(w * 0.5, 0);
  ctx.lineTo(w * 0.5, h);
  ctx.stroke();

  ctx.fillStyle = "rgba(43, 127, 255, 0.16)";
  ctx.fillRect(0, h * 0.18, w * 0.19, h * 0.64);
  ctx.strokeStyle = "rgba(43, 127, 255, 0.65)";
  ctx.strokeRect(1, 1, w * 0.27, h - 2);

  ctx.fillStyle = "rgba(240, 68, 68, 0.16)";
  ctx.fillRect(w * 0.81, h * 0.18, w * 0.19, h * 0.64);
  ctx.strokeStyle = "rgba(240, 68, 68, 0.65)";
  ctx.strokeRect(w * 0.73, 1, w * 0.27 - 1, h - 2);

  ctx.strokeStyle = "rgba(255,255,255,0.35)";
  ctx.lineWidth = 2;
  ctx.strokeRect(1, 1, w - 2, h - 2);
}

function fieldToPx(canvas, mx, my) {
  return {
    x: (mx / FIELD_L) * canvas.width,
    y: (my / FIELD_W) * canvas.height,
  };
}

// Render Setup Field in Modal
function renderSetupField() {
  const canvas = document.getElementById("setupFieldCanvas");
  drawBaseField(canvas);
  const ctx = canvas.getContext("2d");

  const labels = {
    1: document.getElementById("blueTeam1").value || "B1",
    2: document.getElementById("blueTeam2").value || "B2",
    3: document.getElementById("blueTeam3").value || "B3",
    4: document.getElementById("redTeam1").value || "R1",
    5: document.getElementById("redTeam2").value || "R2",
    6: document.getElementById("redTeam3").value || "R3",
  };

  for (let slot = 1; slot <= 6; slot++) {
    const pos = startingPositions[slot];
    const pt = fieldToPx(canvas, pos.x, pos.y);
    const isBlue = slot <= 3;
    ctx.beginPath();
    ctx.arc(pt.x, pt.y, slot === selectedStartSlot ? 16 : 13, 0, Math.PI * 2);
    ctx.fillStyle = isBlue ? "#2B7FFF" : "#F04444";
    ctx.fill();
    ctx.lineWidth = slot === selectedStartSlot ? 3 : 1.5;
    ctx.strokeStyle = slot === selectedStartSlot ? "#F3D674" : "#FFFFFF";
    ctx.stroke();

    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 11px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(labels[slot], pt.x, pt.y);
  }
}

document.getElementById("setupFieldCanvas").addEventListener("click", (e) => {
  const canvas = e.target;
  const rect = canvas.getBoundingClientRect();
  const relX = (e.clientX - rect.left) / rect.width;
  const relY = (e.clientY - rect.top) / rect.height;
  startingPositions[selectedStartSlot] = {
    x: Number((relX * FIELD_L).toFixed(2)),
    y: Number((relY * FIELD_W).toFixed(2)),
  };
  renderSetupField();
});

document.querySelectorAll("#startSlotSelector .slot-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document
      .querySelectorAll("#startSlotSelector .slot-btn")
      .forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    selectedStartSlot = Number(btn.dataset.slot);
    renderSetupField();
  });
});

document.querySelectorAll(".team-in").forEach((inp) => {
  inp.addEventListener("input", renderSetupField);
});

// Modal Open/Close
function openConfigModal() {
  document.getElementById("configModal").classList.remove("hidden");
  document.getElementById("cfgErrorMsg").classList.add("hidden");
  renderSetupField();
}

function closeConfigModal() {
  document.getElementById("configModal").classList.add("hidden");
}

document.getElementById("btnHeroNewMatch").addEventListener("click", () => {
  switchPage("live");
  openConfigModal();
});
document.getElementById("btnDashNewMatch").addEventListener("click", () => {
  switchPage("live");
  openConfigModal();
});
document.getElementById("btnEmptyGoLive").addEventListener("click", () => {
  switchPage("live");
  openConfigModal();
});
document
  .getElementById("btnOpenConfigModal")
  .addEventListener("click", openConfigModal);
document
  .getElementById("btnStageConfigure")
  .addEventListener("click", openConfigModal);
document
  .getElementById("btnCloseConfigModal")
  .addEventListener("click", closeConfigModal);
document
  .getElementById("btnCancelConfig")
  .addEventListener("click", closeConfigModal);
document
  .getElementById("btnHeroDashboard")
  .addEventListener("click", () => switchPage("dashboard"));

// Video Upload
document
  .getElementById("cfgVideoUpload")
  .addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch("/api/upload-video", { method: "POST", body: fd });
    if (res.ok) {
      const data = await res.json();
      document.getElementById("cfgVideoSource").value = data.video_source;
    }
  });

// Submit Pre-Match Config
document
  .getElementById("btnConfirmConfig")
  .addEventListener("click", async () => {
    const errBox = document.getElementById("cfgErrorMsg");
    errBox.classList.add("hidden");

    const payload = {
      match_number: document.getElementById("cfgMatchNum").value.trim() || "M1",
      event_name: document.getElementById("cfgEventName").value.trim(),
      season:
        document.getElementById("cfgSeason").value.trim() || "REBUILT 2026",
      video_source:
        document.getElementById("cfgVideoSource").value.trim() || "input.mp4",
      blue_teams: [
        document.getElementById("blueTeam1").value.trim(),
        document.getElementById("blueTeam2").value.trim(),
        document.getElementById("blueTeam3").value.trim(),
      ],
      red_teams: [
        document.getElementById("redTeam1").value.trim(),
        document.getElementById("redTeam2").value.trim(),
        document.getElementById("redTeam3").value.trim(),
      ],
      starting_positions: startingPositions,
    };

    const res = await fetch("/api/matches/configure", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      const err = await res.json();
      errBox.textContent = err.detail || "Invalid match configuration.";
      errBox.classList.remove("hidden");
      return;
    }

    closeConfigModal();
    document.getElementById("btnStartMatch").disabled = false;
    document.getElementById("liveMatchBadge").textContent =
      `MATCH ${payload.match_number}`;
    document.getElementById("liveBlueList").textContent =
      payload.blue_teams.join(" • ");
    document.getElementById("liveRedList").textContent =
      payload.red_teams.join(" • ");
    document.getElementById("liveSubHeader").textContent =
      `Configured Match ${payload.match_number} — Ready to start CV tracking`;
  });

// Live Controls
async function sendControl(action) {
  await fetch(`/api/live/control?action=${action}`, { method: "POST" });
}
document
  .getElementById("btnStartMatch")
  .addEventListener("click", () => sendControl("start"));
document
  .getElementById("btnPauseMatch")
  .addEventListener("click", () => sendControl("pause"));
document
  .getElementById("btnResumeMatch")
  .addEventListener("click", () => sendControl("resume"));
document
  .getElementById("btnStopMatch")
  .addEventListener("click", () => sendControl("stop"));

// Update Live Workstation UI
function updateLiveWorkstation(msg) {
  const st = msg.state;
  document.getElementById("btnStartMatch").disabled = !(
    st === "configured" || st === "completed"
  );
  document.getElementById("btnPauseMatch").disabled = st !== "running";
  document.getElementById("btnResumeMatch").disabled = st !== "paused";
  document.getElementById("btnStopMatch").disabled = !(
    st === "running" || st === "paused"
  );

  if (msg.match_number) {
    document.getElementById("liveMatchBadge").textContent =
      `MATCH ${msg.match_number}`;
    document.getElementById("liveBlueList").textContent = (
      msg.blue_teams || []
    ).join(" • ");
    document.getElementById("liveRedList").textContent = (
      msg.red_teams || []
    ).join(" • ");
  }

  document.getElementById("livePhaseBadge").textContent =
    msg.phase || "PRE-MATCH";
  document.getElementById("livePhaseBadge").textContent =
    msg.phase || "PRE-MATCH";
  document.getElementById("liveTimer").textContent =
    msg.timer_display || `${Number(msg.match_time_sec || 0).toFixed(1)}s`;
  const timerPill = document.getElementById("liveTimerSourcePill");
  if (timerPill) {
    timerPill.textContent =
      msg.timer_source === "best.pt_timer" ? "Timer: CV Sync" : "Timer: Video";
  }
  document.getElementById("liveFpsPill").textContent =
    `${Number(msg.fps || 0).toFixed(1)} FPS`;
  document.getElementById("liveConfPill").textContent =
    `Conf: ${Math.round((msg.avg_confidence || 0) * 100)}%`;
  document.getElementById("liveFpsPill").textContent =
    `${Number(msg.fps || 0).toFixed(1)} FPS`;
  document.getElementById("liveConfPill").textContent =
    `Conf: ${Math.round((msg.avg_confidence || 0) * 100)}%`;

  const img = document.getElementById("liveVideoImg");
  const ph = document.getElementById("videoPlaceholder");
  if (msg.frame_b64) {
    img.src = `data:image/jpeg;base64,${msg.frame_b64}`;
    img.classList.remove("hidden");
    ph.classList.add("hidden");
  }

  const evBox = document.getElementById("liveEventsList");
  if (msg.events && msg.events.length > 0) {
    evBox.innerHTML = msg.events
      .slice()
      .reverse()
      .map(
        (e) =>
          `<div><strong>[${e.timestamp_sec}s | ${e.phase}]</strong> Team ${e.team_number}: ${e.event_type}</div>`,
      )
      .join("");
  }

  renderLiveField();
  updateRobotInspector();

  if (st === "completed") {
    loadDashboard();
  }
}

// Layer Tabs
document.querySelectorAll("#fieldLayerTabs .layer-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document
      .querySelectorAll("#fieldLayerTabs .layer-btn")
      .forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    activeFieldLayer = btn.dataset.layer;
    renderLiveField();
  });
});

function renderLiveField() {
  const canvas = document.getElementById("frcFieldCanvas");
  drawBaseField(canvas);
  if (!currentTelemetry || !currentTelemetry.robots) return;

  const ctx = canvas.getContext("2d");
  const robots = currentTelemetry.robots;

  Object.entries(robots).forEach(([slot, r]) => {
    const isBlue = r.alliance === "blue";
    const color = isBlue ? "#2B7FFF" : "#F04444";
    const trail = r.trajectory || [];

    if (
      (activeFieldLayer === "trails" || activeFieldLayer === "live") &&
      trail.length > 1
    ) {
      ctx.beginPath();
      trail.forEach((pt, i) => {
        const p = fieldToPx(canvas, pt[0], pt[1]);
        if (i === 0) ctx.moveTo(p.x, p.y);
        else ctx.lineTo(p.x, p.y);
      });
      ctx.strokeStyle = isBlue
        ? "rgba(43, 127, 255, 0.55)"
        : "rgba(240, 68, 68, 0.55)";
      ctx.lineWidth = activeFieldLayer === "trails" ? 3 : 1.8;
      ctx.stroke();
    }

    if (activeFieldLayer === "heatmap" && trail.length > 0) {
      trail.forEach((pt) => {
        const p = fieldToPx(canvas, pt[0], pt[1]);
        ctx.beginPath();
        ctx.arc(p.x, p.y, 14, 0, Math.PI * 2);
        ctx.fillStyle = isBlue
          ? "rgba(43, 127, 255, 0.08)"
          : "rgba(240, 68, 68, 0.08)";
        ctx.fill();
      });
    }

    const cur = fieldToPx(canvas, r.pos_x, r.pos_y);

    const rad = ((r.heading_deg || 0) * Math.PI) / 180;
    ctx.beginPath();
    ctx.moveTo(cur.x, cur.y);
    ctx.lineTo(cur.x + Math.cos(rad) * 22, cur.y + Math.sin(rad) * 22);
    ctx.strokeStyle = "#F3D674";
    ctx.lineWidth = 2.5;
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(
      cur.x,
      cur.y,
      Number(slot) === selectedRobotSlot ? 17 : 14,
      0,
      Math.PI * 2,
    );
    ctx.fillStyle = color;
    ctx.fill();
    ctx.lineWidth = Number(slot) === selectedRobotSlot ? 3 : 2;
    ctx.strokeStyle =
      Number(slot) === selectedRobotSlot ? "#F3D674" : "#FFFFFF";
    ctx.stroke();

    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 11px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(r.team_number, cur.x, cur.y);
  });
}

document.getElementById("frcFieldCanvas").addEventListener("click", (e) => {
  if (!currentTelemetry || !currentTelemetry.robots) return;
  const canvas = e.target;
  const rect = canvas.getBoundingClientRect();
  const clickX = ((e.clientX - rect.left) / rect.width) * canvas.width;
  const clickY = ((e.clientY - rect.top) / rect.height) * canvas.height;

  let bestSlot = null;
  let bestDist = 28;
  Object.entries(currentTelemetry.robots).forEach(([slot, r]) => {
    const p = fieldToPx(canvas, r.pos_x, r.pos_y);
    const d = Math.hypot(clickX - p.x, clickY - p.y);
    if (d < bestDist) {
      bestDist = d;
      bestSlot = Number(slot);
    }
  });
  selectedRobotSlot = bestSlot;
  renderLiveField();
  updateRobotInspector();
});

function updateRobotInspector() {
  const box = document.getElementById("robotInspector");
  if (
    !selectedRobotSlot ||
    !currentTelemetry ||
    !currentTelemetry.robots[selectedRobotSlot]
  ) {
    box.innerHTML = `<div class="muted">Click any robot on the 2D field to inspect live telemetry and position metrics.</div>`;
    return;
  }
  const r = currentTelemetry.robots[selectedRobotSlot];
  box.innerHTML = `
    <strong>Team ${r.team_number} (${r.alliance.toUpperCase()})</strong> •
    Position: (${r.pos_x}m, ${r.pos_y}m) •
    Distance Traveled: <strong>${Number(r.distance_traveled_m).toFixed(1)}m</strong> •
    CV Fouls Observed: <strong>${r.fouls_detected}</strong>
  `;
}

// Dashboard Loader & Charts
async function loadDashboard() {
  const res = await fetch("/api/dashboard");
  const data = await res.json();

  document.getElementById("homeMatchCount").textContent =
    data.total_matches_recorded;
  document.getElementById("kpiMatches").textContent =
    data.total_matches_recorded;
  document.getElementById("kpiTeams").textContent = data.total_teams_analyzed;
  document.getElementById("kpiRobots").textContent = data.total_robots_tracked;
  document.getElementById("kpiEvents").textContent = data.total_scouting_events;
  document.getElementById("kpiEventMatches").textContent =
    data.matches_in_current_event;

  const recentBox = document.getElementById("homeRecentList");
  if (data.matches && data.matches.length > 0) {
    recentBox.innerHTML = data.matches
      .slice(0, 4)
      .map(
        (m) => `
        <div class="recent-card" onclick="switchPage('dashboard')">
          <strong>Match ${m.match_number}</strong> <span class="muted">(${m.match_date})</span><br/>
          <span style="color:#7FB2FF">Blue: ${m.blue_teams.join(", ")}</span><br/>
          <span style="color:#FCA5A5">Red: ${m.red_teams.join(", ")}</span>
        </div>`,
      )
      .join("");
  }

  const emptyEl = document.getElementById("dashEmptyState");
  const dataEl = document.getElementById("dashDataContainer");
  if (!data.matches || data.matches.length === 0) {
    emptyEl.classList.remove("hidden");
    dataEl.classList.add("hidden");
    return;
  }

  emptyEl.classList.add("hidden");
  dataEl.classList.remove("hidden");

  renderDashboardCharts(data.teams || []);

  const query = (
    document.getElementById("matchSearchInput").value || ""
  ).toLowerCase();
  const mBody = document.querySelector("#matchesTable tbody");
  mBody.innerHTML = data.matches
    .filter((m) => {
      const hay =
        `${m.match_number} ${m.event_name} ${m.blue_teams.join(" ")} ${m.red_teams.join(" ")}`.toLowerCase();
      return hay.includes(query);
    })
    .map(
      (m) => `
      <tr data-match-id="${m.id}">
        <td><strong>${m.match_number}</strong></td>
        <td>${m.blue_teams.join(", ")}</td>
        <td>${m.red_teams.join(", ")}</td>
        <td>${m.match_date}</td>
        <td>${m.status}</td>
        <td>${m.verification_status}</td>
      </tr>`,
    )
    .join("");

  mBody.querySelectorAll("tr").forEach((tr) => {
    tr.addEventListener("click", () => inspectMatchDetail(tr.dataset.matchId));
  });

  const tBody = document.querySelector("#teamsTable tbody");
  tBody.innerHTML = (data.teams || [])
    .map(
      (t) => `
      <tr>
        <td><strong>#${t.team_number}</strong></td>
        <td>${t.matches_played}</td>
        <td>${t.avg_distance_m}m</td>
        <td>${t.avg_speed_mps} m/s</td>
        <td>${t.avg_fouls}</td>
        <td>${t.consistency_pct}%</td>
      </tr>`,
    )
    .join("");
}

function renderDashboardCharts(teams) {
  drawBarChart(
    document.getElementById("teamDistanceChart"),
    "Average Match Travel Distance (m)",
    teams.slice(0, 8),
    (t) => t.avg_distance_m,
    "#38BDF8",
  );
  drawBarChart(
    document.getElementById("teamDisciplineChart"),
    "Discipline & Clean Play Rating (%)",
    teams.slice(0, 8),
    (t) => t.consistency_pct,
    "#D4AF37",
  );
}

function drawBarChart(canvas, title, items, valueFn, barColor) {
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  ctx.fillStyle = "#F4F7FC";
  ctx.font = "bold 13px sans-serif";
  ctx.textAlign = "left";
  ctx.fillText(title, 12, 20);

  if (!items || items.length === 0) {
    ctx.fillStyle = "#A9B8D4";
    ctx.font = "12px sans-serif";
    ctx.fillText("No recorded team data yet.", 12, 50);
    return;
  }

  const maxVal = Math.max(10, ...items.map(valueFn));
  const padLeft = 36;
  const padBottom = 28;
  const padTop = 36;
  const chartH = h - padTop - padBottom;
  const chartW = w - padLeft - 16;
  const step = chartW / items.length;
  const barW = Math.min(44, step * 0.62);

  items.forEach((item, idx) => {
    const val = Number(valueFn(item) || 0);
    const barH = (val / maxVal) * chartH;
    const x = padLeft + idx * step + (step - barW) * 0.5;
    const y = padTop + chartH - barH;

    ctx.fillStyle = barColor;
    ctx.fillRect(x, y, barW, barH);

    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 11px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(val.toFixed(1), x + barW * 0.5, y - 5);

    ctx.fillStyle = "#A9B8D4";
    ctx.font = "11px sans-serif";
    ctx.fillText(`#${item.team_number}`, x + barW * 0.5, h - 10);
  });
}

document
  .getElementById("matchSearchInput")
  .addEventListener("input", loadDashboard);

// Match Breakdown & Specific Robot Heatmap
async function inspectMatchDetail(matchId) {
  const res = await fetch(`/api/matches/${matchId}`);
  if (!res.ok) return;
  const m = await res.json();
  inspectedMatchData = m;

  document.getElementById("detailTitle").textContent =
    `Match ${m.match_number} — Robot Breakdown & Heatmap (${m.verification_status})`;
  document.getElementById("detailBody").innerHTML = (m.robots || [])
    .map(
      (r, idx) => `
      <div class="robot-stat-card ${r.alliance}" style="cursor:pointer;" onclick="selectHeatmapRobot(${idx})">
        <strong>Team #${r.team_number} (${r.alliance.toUpperCase()})</strong>
        <div class="muted">Start: (${r.start_x}m, ${r.start_y}m)</div>
        <div>Distance: <strong>${r.distance_traveled_m}m</strong> (${r.avg_speed_mps} m/s)</div>
        <div>CV Fouls: <strong>${r.fouls_detected}</strong></div>
      </div>`,
    )
    .join("");

  const controls = document.getElementById("heatmapControls");
  const select = document.getElementById("heatmapRobotSelect");
  const wrap = document.getElementById("detailHeatmapWrap");

  if (m.robots && m.robots.length > 0) {
    controls.classList.remove("hidden");
    wrap.classList.remove("hidden");
    select.innerHTML = m.robots
      .map(
        (r, idx) =>
          `<option value="${idx}">#${r.team_number} (${r.alliance.toUpperCase()}) — ${r.distance_traveled_m}m</option>`,
      )
      .join("");
    renderDetailRobotHeatmap(0);
  } else {
    controls.classList.add("hidden");
    wrap.classList.add("hidden");
  }
}

function selectHeatmapRobot(robotIndex) {
  const select = document.getElementById("heatmapRobotSelect");
  if (!select) return;
  select.value = String(robotIndex);
  renderDetailRobotHeatmap(robotIndex);
}

document
  .getElementById("heatmapRobotSelect")
  .addEventListener("change", (e) => {
    renderDetailRobotHeatmap(Number(e.target.value));
  });

function renderDetailRobotHeatmap(robotIndex) {
  if (!inspectedMatchData || !inspectedMatchData.robots) return;
  const robot = inspectedMatchData.robots[robotIndex];
  if (!robot) return;

  const canvas = document.getElementById("detailHeatmapCanvas");
  drawBaseField(canvas);
  const ctx = canvas.getContext("2d");
  const trail = robot.trajectory || [];

  const legend = document.getElementById("detailHeatmapLegend");
  if (trail.length === 0) {
    legend.textContent = `No recorded trajectory points for Team #${robot.team_number} in this match.`;
    return;
  }

  ctx.save();
  ctx.globalCompositeOperation = "lighter";
  trail.forEach((pt) => {
    const p = fieldToPx(canvas, pt[0], pt[1]);
    const radius = 26;
    const grad = ctx.createRadialGradient(p.x, p.y, 2, p.x, p.y, radius);
    grad.addColorStop(0, "rgba(255, 65, 20, 0.22)");
    grad.addColorStop(0.5, "rgba(255, 190, 0, 0.10)");
    grad.addColorStop(1, "rgba(0, 140, 255, 0.0)");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
    ctx.fill();
  });
  ctx.restore();

  if (trail.length > 1) {
    ctx.beginPath();
    trail.forEach((pt, i) => {
      const p = fieldToPx(canvas, pt[0], pt[1]);
      if (i === 0) ctx.moveTo(p.x, p.y);
      else ctx.lineTo(p.x, p.y);
    });
    ctx.strokeStyle = "rgba(255, 255, 255, 0.55)";
    ctx.lineWidth = 1.6;
    ctx.stroke();
  }

  const startPt = fieldToPx(canvas, trail[0][0], trail[0][1]);
  ctx.beginPath();
  ctx.arc(startPt.x, startPt.y, 8, 0, Math.PI * 2);
  ctx.fillStyle = "#22C55E";
  ctx.fill();
  ctx.strokeStyle = "#FFFFFF";
  ctx.lineWidth = 2;
  ctx.stroke();

  const endPt = fieldToPx(
    canvas,
    trail[trail.length - 1][0],
    trail[trail.length - 1][1],
  );
  ctx.beginPath();
  ctx.arc(endPt.x, endPt.y, 8, 0, Math.PI * 2);
  ctx.fillStyle = "#F3D674";
  ctx.fill();
  ctx.strokeStyle = "#FFFFFF";
  ctx.lineWidth = 2;
  ctx.stroke();

  legend.innerHTML = `Showing heatmap for <strong>Team #${robot.team_number}</strong> (${trail.length} samples) • <span style="color:#22C55E">● Start</span> • <span style="color:#F3D674">● End</span> • Bright red/yellow zones indicate high dwell time.`;
}

// Homography Calibration
let calibImg = new Image();
let calibImgDims = { w: 1280, h: 540 };
let calibPoints = [];

function renderCalibCanvas() {
  const canvas = document.getElementById("calibCanvas");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  if (calibImg.src) {
    ctx.drawImage(calibImg, 0, 0, canvas.width, canvas.height);
  } else {
    ctx.fillStyle = "#08183A";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
  }

  if (calibPoints.length > 1) {
    ctx.beginPath();
    calibPoints.forEach((pt, i) => {
      const cx = (pt[0] / calibImgDims.w) * canvas.width;
      const cy = (pt[1] / calibImgDims.h) * canvas.height;
      if (i === 0) ctx.moveTo(cx, cy);
      else ctx.lineTo(cx, cy);
    });
    if (calibPoints.length === 4) ctx.closePath();
    ctx.strokeStyle = "#F3D674";
    ctx.lineWidth = 2.5;
    ctx.stroke();
  }

  const cornerNames = [
    "1: Top-Left",
    "2: Top-Right",
    "3: Bottom-Right",
    "4: Bottom-Left",
  ];
  calibPoints.forEach((pt, idx) => {
    const cx = (pt[0] / calibImgDims.w) * canvas.width;
    const cy = (pt[1] / calibImgDims.h) * canvas.height;
    ctx.beginPath();
    ctx.arc(cx, cy, 8, 0, Math.PI * 2);
    ctx.fillStyle = "#22C55E";
    ctx.fill();
    ctx.strokeStyle = "#FFFFFF";
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.fillStyle = "#F3D674";
    ctx.font = "bold 12px sans-serif";
    ctx.fillText(cornerNames[idx], cx + 10, cy - 6);
  });

  document.getElementById("calibStatusLabel").textContent =
    `Points selected: ${calibPoints.length} / 4`;
  document.getElementById("btnSaveCalib").disabled = calibPoints.length !== 4;
}

async function loadCalibSampleFrame() {
  const src =
    document.getElementById("calibVideoPath").value.trim() || "input.mp4";
  const res = await fetch(
    `/api/calibration/sample-frame?video_source=${encodeURIComponent(src)}`,
  );
  if (!res.ok) {
    alert("Could not load video frame. Check the file path.");
    return;
  }
  const data = await res.json();
  calibImgDims = { w: data.width, h: data.height };
  calibImg.onload = () => renderCalibCanvas();
  calibImg.src = `data:image/jpeg;base64,${data.frame_b64}`;
}

document.getElementById("btnOpenCalibModal").addEventListener("click", () => {
  document.getElementById("calibVideoPath").value =
    document.getElementById("cfgVideoSource").value || "input.mp4";
  document.getElementById("calibModal").classList.remove("hidden");
  calibPoints = [];
  loadCalibSampleFrame();
});
document
  .getElementById("btnCloseCalibModal")
  .addEventListener("click", () =>
    document.getElementById("calibModal").classList.add("hidden"),
  );
document
  .getElementById("btnCancelCalib")
  .addEventListener("click", () =>
    document.getElementById("calibModal").classList.add("hidden"),
  );
document
  .getElementById("btnLoadCalibFrame")
  .addEventListener("click", loadCalibSampleFrame);
document.getElementById("btnResetCalibPoints").addEventListener("click", () => {
  calibPoints = [];
  renderCalibCanvas();
});

document.getElementById("calibCanvas").addEventListener("click", (e) => {
  if (calibPoints.length >= 4) return;
  const rect = e.target.getBoundingClientRect();
  const realX = ((e.clientX - rect.left) / rect.width) * calibImgDims.w;
  const realY = ((e.clientY - rect.top) / rect.height) * calibImgDims.h;
  calibPoints.push([Number(realX.toFixed(1)), Number(realY.toFixed(1))]);
  renderCalibCanvas();
});

document.getElementById("btnSaveCalib").addEventListener("click", async () => {
  const res = await fetch("/api/calibrate-homography", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ image_points: calibPoints }),
  });
  if (res.ok) {
    document.getElementById("calibModal").classList.add("hidden");
    refreshSystemStatus();
  }
});

// AI Strategy Bot & Tactical Paths
function parseTeams(str) {
  return str
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function renderStrategyField() {
  const canvas = document.getElementById("strategyFieldCanvas");
  drawBaseField(canvas);
  const ctx = canvas.getContext("2d");

  latestStrategyPaths.forEach((pathObj) => {
    const pts = pathObj.waypoints || [];
    if (pts.length < 2) return;

    ctx.save();
    ctx.strokeStyle = pathObj.color || "#F3D674";
    ctx.lineWidth = 3;
    ctx.setLineDash([7, 5]);
    ctx.beginPath();
    pts.forEach((wp, idx) => {
      const px = fieldToPx(canvas, wp[0], wp[1]);
      if (idx === 0) ctx.moveTo(px.x, px.y);
      else ctx.lineTo(px.x, px.y);
    });
    ctx.stroke();
    ctx.setLineDash([]);

    const startPx = fieldToPx(canvas, pts[0][0], pts[0][1]);
    ctx.beginPath();
    ctx.arc(startPx.x, startPx.y, 7, 0, Math.PI * 2);
    ctx.fillStyle = pathObj.color || "#F3D674";
    ctx.fill();

    const pPrev = fieldToPx(
      canvas,
      pts[pts.length - 2][0],
      pts[pts.length - 2][1],
    );
    const pEnd = fieldToPx(
      canvas,
      pts[pts.length - 1][0],
      pts[pts.length - 1][1],
    );
    const angle = Math.atan2(pEnd.y - pPrev.y, pEnd.x - pPrev.x);
    ctx.beginPath();
    ctx.moveTo(pEnd.x, pEnd.y);
    ctx.lineTo(
      pEnd.x - 12 * Math.cos(angle - 0.4),
      pEnd.y - 12 * Math.sin(angle - 0.4),
    );
    ctx.lineTo(
      pEnd.x - 12 * Math.cos(angle + 0.4),
      pEnd.y - 12 * Math.sin(angle + 0.4),
    );
    ctx.closePath();
    ctx.fillStyle = pathObj.color || "#F3D674";
    ctx.fill();
    ctx.restore();
  });

  latestStrategyOverlays.forEach((ov) => {
    const p = fieldToPx(canvas, ov.x, ov.y);
    const radPx = (ov.radius / FIELD_L) * canvas.width;
    ctx.beginPath();
    ctx.arc(p.x, p.y, radPx, 0, Math.PI * 2);
    ctx.fillStyle =
      ov.type === "offensive_zone"
        ? "rgba(212, 175, 55, 0.22)"
        : "rgba(43, 127, 255, 0.22)";
    ctx.fill();
    ctx.strokeStyle = "#F3D674";
    ctx.lineWidth = 1.8;
    ctx.stroke();

    ctx.fillStyle = "#FFFFFF";
    ctx.font = "bold 11px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(ov.label, p.x, p.y - 14);
  });
}

document
  .getElementById("btnGenerateStrategy")
  .addEventListener("click", async () => {
    const ourTeams = parseTeams(document.getElementById("stratOurTeams").value);
    const oppTeams = parseTeams(document.getElementById("stratOppTeams").value);
    const ourAlliance = document.getElementById("stratOurAlliance").value;

    const res = await fetch("/api/strategy", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        our_alliance: ourAlliance,
        our_teams: ourTeams,
        opp_teams: oppTeams,
      }),
    });
    const st = await res.json();
    document.getElementById("stratEpistemicBadge").textContent =
      st.epistemic_label || "Strategy Ready";

    const body = document.getElementById("strategyBriefingBody");
    body.innerHTML = `
    <div class="strat-block"><h4>Overview</h4><p>${st.summary}</p></div>
    <div class="strat-block"><h4>Recommended Robot Roles</h4>${
      (st.roles || [])
        .map(
          (r) =>
            `<div><strong>#${r.team_number} — ${r.role}</strong> (${r.evidence_type}): ${r.rationale}</div>`,
        )
        .join("") || "No roles yet."
    }</div>
    <div class="strat-block"><h4>Autonomous &amp; Teleop Plan</h4><p><strong>Auto:</strong> ${st.auto_strategy}</p><p><strong>Teleop:</strong> ${st.teleop_strategy}</p></div>
    <div class="strat-block"><h4>Opponent Weaknesses &amp; Threats</h4><p>${(st.opponent_weaknesses || []).join(" ")}</p><p>${(st.threats || []).join(" ")}</p></div>
    <div class="strat-block"><h4>Expected Performance &amp; Uncertainty</h4><p>${JSON.stringify(st.expected_performance)}</p></div>
  `;

    latestStrategyOverlays = st.field_overlays || [];
    latestStrategyPaths = st.field_paths || [];
    renderStrategyField();
  });

document.getElementById("btnSendChat").addEventListener("click", async () => {
  const input = document.getElementById("stratChatInput");
  const q = input.value.trim();
  if (!q) return;
  input.value = "";

  const msgs = document.getElementById("stratChatMessages");
  msgs.innerHTML += `<div class="chat-msg user">${q}</div>`;

  const res = await fetch("/api/strategy", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      our_alliance: document.getElementById("stratOurAlliance").value,
      our_teams: parseTeams(document.getElementById("stratOurTeams").value),
      opp_teams: parseTeams(document.getElementById("stratOppTeams").value),
      question: q,
    }),
  });
  const ans = await res.json();
  msgs.innerHTML += `<div class="chat-msg"><strong>[${ans.category}]</strong> ${ans.answer}</div>`;
  msgs.scrollTop = msgs.scrollHeight;
});

// Init
refreshSystemStatus();
connectWebSocket();
loadDashboard();
renderLiveField();
renderStrategyField();
