const FIELD_L = 16.5;
const FIELD_W = 8.2;

const fieldBgImg = new Image();
let fieldBgLoaded = false;

fieldBgImg.onload = () => {
  fieldBgLoaded = true;
  renderLiveField();
  renderStrategyField();
  renderSetupField();
  if (inspectedMatchData) {
    const sel = document.getElementById("heatmapRobotSelect");
    renderDetailRobotHeatmap(Number(sel ? sel.value : 0));
  }
};

fieldBgImg.onerror = () => {
  console.error("Missing field image at /static/field_2026.png");
};

fieldBgImg.src = "/static/field_2026.png?v=2026";

let currentLang = "he";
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

const I18N = {
  he: {
    nav_home: "בית",
    nav_dashboard: "לוח בקרה ונתונים",
    nav_live: "ניתוח מקצה חי",
    nav_strategy: "יועץ אסטרטגיה AI",
    status_connecting: "מתחבר...",
    lbl_lang: "שפת ממשק / Language",
    lbl_hw: "מצב ביצועי חומרה",
    hw_auto: "אוטומטי (מותאם)",
    hw_eco: "חיסכון (מעבד חלש)",
    hw_bal: "מאוזן",
    hw_high: "גבוה (GPU)",
    season_lbl: "עונה",
    hero_title: "SCOUTSOWRD — מערכת סקאוטינג וטלמטריה אוטונומית ל-FRC",
    hero_desc:
      "מעקב ראייה ממוחשבת בזמן אמת, קריאת שעון מקצה אוטומטית, מיפוי דו-ממדי למגרש, זיהוי עבירות ומפות חום, ואסטרטגיית בריתות מבוססת נתונים המסונכרנת לענן בין כל מחשבי הקבוצה.",
    btn_start_match: "+ התחל מקצה חדש",
    btn_open_dash: "פתח לוח בקרה",
    stat_hw: "עיבוד מקומי",
    stat_db: "חיבור מסד נתונים",
    stat_calib: "כיול מגרש 2D",
    stat_matches: "מקצים שנשמרו",
    recent_matches_title: "מקצים אחרונים שנרשמו",
    view_all_hist: "לכל היסטוריית המקצים ←",
    no_matches_home:
      "עדיין לא נרשמו מקצים. לחץ על <strong>התחל מקצה חדש</strong> כדי להגדיר ולנתח מקצה.",
    dash_title: "לוח בקרה ואנליטיקת סקאוטינג",
    dash_sub: "נתוני טלמטריה אמפיריים המסונכרנים מכלל המחשבים המחוברים",
    btn_new_match: "+ מקצה חדש",
    kpi_matches: "מקצים שנשמרו",
    kpi_teams: "קבוצות שנותחו",
    kpi_robots: "רובוטים במעקב",
    kpi_events: "אירועי סקאוטינג",
    kpi_ev_matches: "מקצים באירוע הנוכחי",
    empty_dash_title: "עדיין לא נרשמו נתוני סקאוטינג",
    empty_dash_desc:
      "כל הסטטיסטיקות בלוח הבקרה מופקות אך ורק ממקצים אמיתיים שנשמרו. הגדר והפעל מקצה בלשונית <strong>ניתוח מקצה חי</strong>.",
    btn_cfg_first: "הגדר מקצה ראשון",
    charts_title: "גרפים להשוואת ביצועי קבוצות",
    charts_pill: "השוואת טלמטריית CV",
    saved_matches_title: "היסטוריית מקצים שמורים",
    th_match: "מקצה",
    th_blue: "ברית כחולה",
    th_red: "ברית אדומה",
    th_date: "תאריך",
    th_status: "סטטוס",
    th_ver: "אימות",
    team_comp_title: "השוואת טלמטריה בין קבוצות",
    th_team: "קבוצה",
    th_mp: "מקצים",
    th_dist: "מרחק ממוצע (מ׳)",
    th_spd: "מהירות ממוצעת",
    th_fouls: "עבירות/מקצה",
    th_disc: "משמעת",
    detail_prompt: "בחר מקצה מהטבלה למעלה כדי להציג פירוט רובוטים ומפת חום",
    lbl_heatmap_robot: "מפת חום לרובוט:",
    live_title: "עמדת סקאוטינג וניתוח מקצה חי",
    live_sub: "נדרשת הגדרת מקצה לפני תחילת המעקב",
    btn_calib: "⌖ כיול מגרש 2D",
    btn_cfg_match: "הגדרת מקצה חדש",
    lbl_blue_short: "כחול:",
    lbl_red_short: "אדום:",
    stage_placeholder:
      "הגדר את 6 הקבוצות המשתתפות ואת עמדות הפתיחה שלהן כדי להתחיל מעקב ראייה ממוחשבת.",
    btn_cfg_match_plus: "+ הגדר מקצה",
    ctrl_start: "▶ התחל",
    ctrl_pause: "❚❚ השהה",
    ctrl_resume: "↻ המשך",
    ctrl_stop: "■ עצור ושמור בענן",
    events_feed_title: "אירועי סקאוטינג שזוהו (מסונכרן עם שעון המקצה)",
    no_events_yet: "טרם זוהו אירועים.",
    field_2d_title: "מפת מגרש REBUILT 2026 דו-ממדית (16.5מ׳ × 8.2מ׳)",
    layer_live: "חי",
    layer_trails: "מסלולים",
    layer_heat: "צפיפות",
    layer_ev: "אירועים",
    inspector_hint:
      "לחץ על רובוט כלשהו במפת המגרש כדי להציג נתוני טלמטריה חיים.",
    strat_title: "יועץ אסטרטגיית בריתות AI — SCOUTSOWRD",
    strat_sub:
      "המלצות טקטיות ונתיבי מגרש המבוססים על כלל נתוני הסקאוטינג השמורים",
    lbl_our_alliance: "הברית שלנו",
    opt_blue: "הברית הכחולה",
    opt_red: "הברית האדומה",
    lbl_our_teams: "3 הקבוצות שלנו (מופרדות בפסיק)",
    lbl_opp_teams: "3 קבוצות היריב (מופרדות בפסיק)",
    btn_gen_strat: "צור תוכנית אסטרטגית",
    briefing_title: "תדריך טקטי",
    awaiting_input: "ממתין לנתונים",
    strat_empty:
      "הזן את מספרי הקבוצות של הברית שלנו ושל היריב למעלה כדי להפיק דוח אסטרטגיה ומסלולי תנועה על המגרש.",
    btn_ask: "שאל",
    strat_map_title: "מפת אסטרטגיה חזותית ומסלולים טקטיים",
    cfg_modal_title: "הגדרת מקצה חדש (חובה)",
    cfg_sec1: "1. פרטי מקצה ומקור וידאו",
    cfg_match_num: "מספר מקצה *",
    cfg_event: "שם התחרות / אירוע",
    cfg_season: "עונת FRC",
    cfg_vid_src: "נתיב קובץ וידאו / אינדקס מצלמה",
    cfg_upload: "או העלה סרטון מקצה (.mp4):",
    cfg_sec2: "2. קבוצות משתתפות (הזנה ידנית)",
    cfg_sec3: "3. קביעת עמדות פתיחה על מפת המגרש",
    cfg_sec3_desc:
      "בחר משבצת רובוט למטה, ולאחר מכן לחץ על נקודת ההתחלה שלו במגרש:",
    btn_cancel: "ביטול",
    btn_confirm_cfg: "אשר והתחל מעקב",
    calib_modal_title: "כיול פרספקטיבה דו-ממדית (Homography)",
    calib_vid_lbl: "מקור וידאו לדגימת תמונה",
    btn_load_frame: "טען פריים",
    btn_reset_pts: "אפס נקודות",
    btn_save_calib: "שמור כיול 2D",
  },
  en: {
    nav_home: "Home",
    nav_dashboard: "Dashboard",
    nav_live: "Live Matches",
    nav_strategy: "AI Strategy Bot",
    status_connecting: "Connecting...",
    lbl_lang: "Language / שפה",
    lbl_hw: "Hardware Mode",
    hw_auto: "Auto (Adaptive)",
    hw_eco: "Eco (Weak CPU)",
    hw_bal: "Balanced",
    hw_high: "High (GPU)",
    season_lbl: "SEASON",
    hero_title: "SCOUTSOWRD — Autonomous FRC Scouting Platform",
    hero_desc:
      "Real-time computer vision tracking, automatic match timer OCR synchronization, 2D homography field projection, heatmaps, and cloud-synced alliance strategy across all team computers.",
    btn_start_match: "+ Start New Match",
    btn_open_dash: "Open Dashboard",
    stat_hw: "Local Processing",
    stat_db: "Database Sync",
    stat_calib: "2D Homography",
    stat_matches: "Recorded Matches",
    recent_matches_title: "Recent Recorded Matches",
    view_all_hist: "View All History →",
    no_matches_home:
      "No recorded matches yet. Click <strong>Start New Match</strong> to configure and analyze your first match.",
    dash_title: "Scouting Analytics Dashboard",
    dash_sub: "Empirical telemetry synced across all connected computers",
    btn_new_match: "+ New Match",
    kpi_matches: "Matches Recorded",
    kpi_teams: "Teams Analyzed",
    kpi_robots: "Robots Tracked",
    kpi_events: "Scouting Events",
    kpi_ev_matches: "Current Event Matches",
    empty_dash_title: "No Scouting Data Recorded Yet",
    empty_dash_desc:
      "All statistics on this dashboard are generated strictly from real recorded matches. Configure and run a match in <strong>Live Matches</strong>.",
    btn_cfg_first: "Configure First Match",
    charts_title: "Team Performance Analytics Charts",
    charts_pill: "CV Telemetry Comparison",
    saved_matches_title: "Saved Match History",
    th_match: "Match",
    th_blue: "Blue Alliance",
    th_red: "Red Alliance",
    th_date: "Date",
    th_status: "Status",
    th_ver: "Verification",
    team_comp_title: "Team Telemetry Comparison",
    th_team: "Team",
    th_mp: "Matches",
    th_dist: "Avg Travel (m)",
    th_spd: "Avg Speed",
    th_fouls: "CV Fouls/M",
    th_disc: "Discipline",
    detail_prompt:
      "Select a saved match above to inspect full robot breakdown & heatmap",
    lbl_heatmap_robot: "Robot Heatmap:",
    live_title: "Live Match Scouting Workstation",
    live_sub: "Pre-match configuration required before tracking",
    btn_calib: "⌖ Calibrate 2D Field",
    btn_cfg_match: "Configure New Match",
    lbl_blue_short: "BLUE:",
    lbl_red_short: "RED:",
    stage_placeholder:
      "Configure the 6 participating teams and starting positions to initialize live CV tracking.",
    btn_cfg_match_plus: "+ Configure Match",
    ctrl_start: "▶ Start",
    ctrl_pause: "❚❚ Pause",
    ctrl_resume: "↻ Resume",
    ctrl_stop: "■ Stop & Save",
    events_feed_title: "Detected Scouting Events (Synced with Match Timer)",
    no_events_yet: "No events detected yet.",
    field_2d_title: "Interactive 2D REBUILT 2026 Field (16.5m × 8.2m)",
    layer_live: "Live",
    layer_trails: "Trajectories",
    layer_heat: "Density",
    layer_ev: "Events",
    inspector_hint:
      "Click any robot on the 2D field to inspect live telemetry and position metrics.",
    strat_title: "SCOUTSOWRD AI Strategy Workstation",
    strat_sub:
      "Evidence-grounded tactical recommendations and field paths from stored scouting telemetry",
    lbl_our_alliance: "Our Alliance",
    opt_blue: "Blue Alliance",
    opt_red: "Red Alliance",
    lbl_our_teams: "Our 3 Teams (comma separated)",
    lbl_opp_teams: "Opposing 3 Teams (comma separated)",
    btn_gen_strat: "Generate Strategy",
    briefing_title: "Tactical Briefing",
    awaiting_input: "Awaiting Input",
    strat_empty:
      "Enter your alliance and opposing alliance team numbers above to generate an evidence-backed strategy report and drawn field routes.",
    btn_ask: "Ask",
    strat_map_title: "Visual Strategy Map & Tactical Paths (2D Field)",
    cfg_modal_title: "New Match Configuration (Mandatory)",
    cfg_sec1: "1. Match & Video Source",
    cfg_match_num: "Match Number *",
    cfg_event: "Event Name",
    cfg_season: "FRC Season",
    cfg_vid_src: "Video File Path / Camera Index",
    cfg_upload: "Or Upload Match Video (.mp4):",
    cfg_sec2: "2. Participating Teams (Manual Entry)",
    cfg_sec3: "3. Assign Starting Positions on 2D Field",
    cfg_sec3_desc:
      "Select a robot slot below, then click its starting position on the 2D field:",
    btn_cancel: "Cancel",
    btn_confirm_cfg: "Confirm & Initialize Tracking",
    calib_modal_title: "2D Field Homography Calibration",
    calib_vid_lbl: "Video Source for Frame Capture",
    btn_load_frame: "Load Frame",
    btn_reset_pts: "Reset Points",
    btn_save_calib: "Save 2D Calibration",
  },
};

function applyLanguage(lang) {
  currentLang = lang;
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "he" ? "rtl" : "ltr";
  const dict = I18N[lang] || I18N.he;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (dict[key]) el.innerHTML = dict[key];
  });
}

document.getElementById("langSelect").addEventListener("change", (e) => {
  applyLanguage(e.target.value);
});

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
    document.getElementById("dbStatusText").textContent =
      eng.db_mode || "DB Ready";
    document.getElementById("homeDbVal").textContent =
      eng.db_mode || "DB Ready";
    document.getElementById("homeCalibVal").textContent = eng.calibrated
      ? "מכויל (Calibrated)"
      : "רשת ברירת מחדל";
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
    wsText.textContent = currentLang === "he" ? "מנוע מחובר" : "Engine Online";
  };

  ws.onclose = () => {
    wsDot.classList.remove("ok");
    wsText.textContent =
      currentLang === "he" ? "מתחבר מחדש..." : "Reconnecting...";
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

// Draw Base 2D FRC Field (REBUILT 2026 Image — Flipped Horizontally: Blue Left, Red Right)
function drawBaseField(canvas) {
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  if (fieldBgLoaded && fieldBgImg.naturalWidth > 0) {
    ctx.save();
    ctx.translate(w, h);
    ctx.scale(-1, -1);
    ctx.drawImage(fieldBgImg, 0, 0, w, h);
    ctx.restore();

    ctx.fillStyle = "rgba(5, 13, 34, 0.22)";
    ctx.fillRect(0, 0, w, h);
  } else {
    const grad = ctx.createLinearGradient(0, 0, w, 0);
    grad.addColorStop(0, "#0A235A");
    grad.addColorStop(0.5, "#0B1D47");
    grad.addColorStop(1, "#3A1328");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);
  }

  ctx.strokeStyle = "rgba(255, 255, 255, 0.12)";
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

  ctx.strokeStyle = "rgba(212, 175, 55, 0.65)";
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
      errBox.textContent = err.detail || "הגדרת מקצה לא תקינה.";
      errBox.classList.remove("hidden");
      return;
    }

    closeConfigModal();
    document.getElementById("btnStartMatch").disabled = false;
    document.getElementById("liveMatchBadge").textContent =
      `מקצה ${payload.match_number}`;
    document.getElementById("liveBlueList").textContent =
      payload.blue_teams.join(" • ");
    document.getElementById("liveRedList").textContent =
      payload.red_teams.join(" • ");
    document.getElementById("liveSubHeader").textContent =
      `מקצה ${payload.match_number} הוגדר — מוכן להתחלת מעקב`;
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
      `מקצה ${msg.match_number}`;
    document.getElementById("liveBlueList").textContent = (
      msg.blue_teams || []
    ).join(" • ");
    document.getElementById("liveRedList").textContent = (
      msg.red_teams || []
    ).join(" • ");
  }

  document.getElementById("livePhaseBadge").textContent =
    msg.phase || "PRE-MATCH";
  document.getElementById("liveTimer").textContent =
    msg.timer_display || `${Number(msg.match_time_sec || 0).toFixed(1)}s`;
  const timerPill = document.getElementById("liveTimerSourcePill");
  if (timerPill) {
    timerPill.textContent =
      msg.timer_source === "best.pt_timer" ? "טיימר: CV Sync" : "טיימר: וידאו";
  }
  document.getElementById("liveFpsPill").textContent =
    `${Number(msg.fps || 0).toFixed(1)} FPS`;
  document.getElementById("liveConfPill").textContent =
    `ביטחון: ${Math.round((msg.avg_confidence || 0) * 100)}%`;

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
          `<div><strong>[${e.timestamp_sec}s | ${e.phase}]</strong> קבוצה ${e.team_number}: ${e.event_type}</div>`,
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
        ? "rgba(43, 127, 255, 0.75)"
        : "rgba(240, 68, 68, 0.75)";
      ctx.lineWidth = activeFieldLayer === "trails" ? 3.2 : 2;
      ctx.stroke();
    }

    if (activeFieldLayer === "heatmap" && trail.length > 0) {
      trail.forEach((pt) => {
        const p = fieldToPx(canvas, pt[0], pt[1]);
        ctx.beginPath();
        ctx.arc(p.x, p.y, 14, 0, Math.PI * 2);
        ctx.fillStyle = isBlue
          ? "rgba(43, 127, 255, 0.12)"
          : "rgba(240, 68, 68, 0.12)";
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
    box.innerHTML = `<div class="muted">${I18N[currentLang].inspector_hint}</div>`;
    return;
  }
  const r = currentTelemetry.robots[selectedRobotSlot];
  box.innerHTML = `
    <strong>קבוצה ${r.team_number} (${r.alliance.toUpperCase()})</strong> •
    מיקום: (${r.pos_x}m, ${r.pos_y}m) •
    מרחק נסיעה: <strong>${Number(r.distance_traveled_m).toFixed(1)}m</strong> •
    עבירות CV: <strong>${r.fouls_detected}</strong>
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
          <strong>מקצה ${m.match_number}</strong> <span class="muted">(${m.match_date})</span><br/>
          <span style="color:#7FB2FF">כחול: ${m.blue_teams.join(", ")}</span><br/>
          <span style="color:#FCA5A5">אדום: ${m.red_teams.join(", ")}</span>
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
    currentLang === "he"
      ? "מרחק נסיעה ממוצע במקצה (מטרים)"
      : "Average Match Travel Distance (m)",
    teams.slice(0, 8),
    (t) => t.avg_distance_m,
    "#38BDF8",
  );
  drawBarChart(
    document.getElementById("teamDisciplineChart"),
    currentLang === "he"
      ? "דירוג משמעת ומשחק נקי (%)"
      : "Discipline & Clean Play Rating (%)",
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

  if (!items || items.length === 0) return;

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
    `מקצה ${m.match_number} — פירוט רובוטים ומפת חום`;
  document.getElementById("detailBody").innerHTML = (m.robots || [])
    .map(
      (r, idx) => `
      <div class="robot-stat-card ${r.alliance}" style="cursor:pointer;" onclick="selectHeatmapRobot(${idx})">
        <strong>קבוצה #${r.team_number} (${r.alliance.toUpperCase()})</strong>
        <div class="muted">התחלה: (${r.start_x}m, ${r.start_y}m)</div>
        <div>מרחק: <strong>${r.distance_traveled_m}m</strong> (${r.avg_speed_mps} m/s)</div>
        <div>עבירות CV: <strong>${r.fouls_detected}</strong></div>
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
    legend.textContent = `אין נקודות מסלול מתועדות עבור קבוצה #${robot.team_number} במקצה זה.`;
    return;
  }

  ctx.save();
  ctx.globalCompositeOperation = "lighter";
  trail.forEach((pt) => {
    const p = fieldToPx(canvas, pt[0], pt[1]);
    const radius = 26;
    const grad = ctx.createRadialGradient(p.x, p.y, 2, p.x, p.y, radius);
    grad.addColorStop(0, "rgba(255, 65, 20, 0.25)");
    grad.addColorStop(0.5, "rgba(255, 190, 0, 0.12)");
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
    ctx.strokeStyle = "rgba(255, 255, 255, 0.65)";
    ctx.lineWidth = 1.8;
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

  legend.innerHTML = `מציג מפת חום עבור <strong>קבוצה #${robot.team_number}</strong> (${trail.length} דגימות) • <span style="color:#22C55E">● התחלה</span> • <span style="color:#F3D674">● סיום</span> • אזורים אדומים/צהובים מצביעים על זמן שהייה ממושך.`;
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
    "1: שמאל-למעלה",
    "2: ימין-למעלה",
    "3: ימין-למטה",
    "4: שמאל-למטה",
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
    `נקודות שנבחרו: ${calibPoints.length} / 4`;
  document.getElementById("btnSaveCalib").disabled = calibPoints.length !== 4;
}

async function loadCalibSampleFrame() {
  const src =
    document.getElementById("calibVideoPath").value.trim() || "input.mp4";
  const res = await fetch(
    `/api/calibration/sample-frame?video_source=${encodeURIComponent(src)}`,
  );
  if (!res.ok) {
    alert("לא ניתן לטעון פריים מהווידאו. בדוק את נתיב הקובץ.");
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
      st.epistemic_label || "אסטרטגיה מוכנה";

    const body = document.getElementById("strategyBriefingBody");
    body.innerHTML = `
    <div class="strat-block"><h4>סקירה כללית</h4><p>${st.summary}</p></div>
    <div class="strat-block"><h4>תפקידי רובוטים מומלצים</h4>${
      (st.roles || [])
        .map(
          (r) =>
            `<div><strong>#${r.team_number} — ${r.role}</strong> (${r.evidence_type}): ${r.rationale}</div>`,
        )
        .join("") || "אין נתונים עדיין."
    }</div>
    <div class="strat-block"><h4>תוכנית אוטונומי וטלאופ</h4><p><strong>Auto:</strong> ${st.auto_strategy}</p><p><strong>Teleop:</strong> ${st.teleop_strategy}</p></div>
    <div class="strat-block"><h4>חולשות ואיומי היריב</h4><p>${(st.opponent_weaknesses || []).join(" ")}</p><p>${(st.threats || []).join(" ")}</p></div>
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
applyLanguage("he");
refreshSystemStatus();
connectWebSocket();
loadDashboard();
renderLiveField();
renderStrategyField();
