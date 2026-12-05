import asyncio
import base64
import gc
import json
import os
import re
import shutil
import sys
import time
import traceback
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from cv_tracker import TopCamBumperTracker
from database import ScoutingDatabase
from homography_utils import compute_homography, load_homography, pixel_to_field_2d
from scout_engine import PinningDetector, StrategyAdvisor, ZoneEngine

BUNDLE_DIR = Path(
    os.environ.get("SCOUTSOWRD_BUNDLE_DIR")
    or getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)
)
APP_DIR = Path(
    os.environ.get("SCOUTSOWRD_APP_DIR")
    or (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent)
)

STATIC_DIR = BUNDLE_DIR / "static"
UPLOADS_DIR = APP_DIR / "uploads"
HOMOGRAPHY_PATH = APP_DIR / "homography_config.json"


def _resolve_resource(rel_name: str) -> str:
    p = Path(rel_name)
    if p.is_absolute() and p.exists():
        return str(p)
    for base in (APP_DIR, BUNDLE_DIR):
        cand = base / rel_name
        if cand.exists():
            return str(cand)
    return str(BUNDLE_DIR / rel_name)


if not HOMOGRAPHY_PATH.exists() and (BUNDLE_DIR / "homography_config.json").exists():
    try:
        shutil.copy2(BUNDLE_DIR / "homography_config.json", HOMOGRAPHY_PATH)
    except Exception:
        pass


try:
    import pytesseract  # type: ignore
    HAS_TESSERACT = True
except ImportError:
    pytesseract = None
    HAS_TESSERACT = False

try:
    from rapidocr_onnxruntime import RapidOCR  # type: ignore
    _RAPID_OCR = RapidOCR()
except Exception:
    _RAPID_OCR = None


class MatchTimerOCR:
    def __init__(self, auto_duration: float = 15.0, teleop_duration: float = 135.0):
        self.auto_duration = auto_duration
        self.teleop_duration = teleop_duration
        self.total_duration = auto_duration + teleop_duration
        self.seen_teleop_high = False
        self.last_raw_text: str | None = None
        self.last_elapsed_sec: float | None = None
        self.last_phase: str | None = None

    @staticmethod
    def _build_variants(crop: np.ndarray) -> list[np.ndarray]:
        up = cv2.resize(crop, None, fx=4.0, fy=4.0, interpolation=cv2.INTER_CUBIC)
        gray = cv2.cvtColor(up, cv2.COLOR_BGR2GRAY)
        _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        inv = cv2.bitwise_not(otsu)
        return [up, otsu, inv]

    def _ocr_single(self, img: np.ndarray) -> str:
        if _RAPID_OCR is not None:
            result, _ = _RAPID_OCR(img)
            if result:
                return "".join(str(item[1]) for item in result).strip()
        elif HAS_TESSERACT and pytesseract is not None:
            cfg = "--psm 7 -c tessedit_char_whitelist=0123456789:"
            return str(pytesseract.image_to_string(img, config=cfg)).strip()
        return ""

    def read_timer(self, crop: np.ndarray | None) -> tuple[str | None, float | None, str | None]:
        if crop is None or crop.size == 0:
            return self.last_raw_text, self.last_elapsed_sec, self.last_phase

        for variant in self._build_variants(crop):
            raw_str = self._ocr_single(variant)
            parsed = self._parse_frc_clock(raw_str)
            if parsed is not None:
                display_clock, elapsed, phase = parsed
                self.last_raw_text = display_clock
                self.last_elapsed_sec = elapsed
                self.last_phase = phase
                return display_clock, elapsed, phase

        return self.last_raw_text, self.last_elapsed_sec, self.last_phase

    def _parse_frc_clock(self, text: str) -> tuple[str, float, str] | None:
        cleaned = re.sub(r"[^0-9:]", "", text)
        if not cleaned:
            return None

        mins = 0
        secs = 0
        if ":" in cleaned:
            parts = [p for p in cleaned.split(":") if p != ""]
            if len(parts) != 2:
                return None
            mins, secs = int(parts[0]), int(parts[1])
        else:
            digits = cleaned
            if len(digits) == 3:
                mins, secs = int(digits[0]), int(digits[1:])
            elif len(digits) in (1, 2):
                mins, secs = 0, int(digits)
            else:
                return None

        if secs > 59 or mins > 3:
            return None

        rem_sec = mins * 60 + secs
        display_clock = f"{mins}:{secs:02d}"

        if rem_sec > int(self.auto_duration):
            self.seen_teleop_high = True

        if not self.seen_teleop_high and rem_sec <= int(self.auto_duration):
            elapsed = max(0.0, self.auto_duration - rem_sec)
            phase = "AUTONOMOUS"
        else:
            elapsed = self.auto_duration + max(0.0, self.teleop_duration - rem_sec)
            phase = "ENDGAME" if rem_sec <= 20 else "TELEOP"

        return display_clock, round(float(elapsed), 1), phase


app = FastAPI(title="SCOUTSOWRD — FRC Autonomous Scouting System")
os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(UPLOADS_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

db = ScoutingDatabase("scouting_data.db")

with open(_resolve_resource("season_config.json"), "r", encoding="utf-8") as f:
    SEASON_CFG = json.load(f)


class MatchConfigRequest(BaseModel):
    match_number: str
    event_name: str = ""
    season: str = SEASON_CFG.get("season_name", "REBUILT 2026")
    video_source: str = "input.mp4"
    blue_teams: list[str]
    red_teams: list[str]
    starting_positions: dict[str, dict[str, float]]


class HomographyCalibRequest(BaseModel):
    image_points: list[list[float]]
    image_width: int | None = None
    image_height: int | None = None


class StrategyRequest(BaseModel):
    our_alliance: str = "blue"
    our_teams: list[str]
    opp_teams: list[str]
    question: str | None = None


class SessionManager:
    def __init__(self):
        self.active_match_id: int | None = None
        self.match_config: dict[str, Any] | None = None
        self.state: str = "idle"
        self.performance_mode: str = "auto"
        self.tracker: TopCamBumperTracker | None = None
        self.h_matrix: np.ndarray | None = load_homography(str(HOMOGRAPHY_PATH))
        self.calib_dims: tuple[int, int] | None = self._load_calib_dims()
        self.clients: set[WebSocket] = set()
        self.task: asyncio.Task | None = None
        self.latest_snapshot: dict[str, Any] = self._empty_snapshot()
        self.last_top_frame: np.ndarray | None = None

    @staticmethod
    def _load_calib_dims() -> tuple[int, int] | None:
        if HOMOGRAPHY_PATH.exists():
            try:
                with open(HOMOGRAPHY_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                w = int(data.get("image_width", 0))
                h = int(data.get("image_height", 0))
                if w > 0 and h > 0:
                    return (w, h)
            except Exception:
                pass
        return None

    def _empty_snapshot(self) -> dict[str, Any]:
        return {
            "type": "telemetry",
            "state": self.state,
            "match_id": self.active_match_id,
            "match_number": self.match_config["match_number"] if self.match_config else None,
            "blue_teams": self.match_config["blue_teams"] if self.match_config else [],
            "red_teams": self.match_config["red_teams"] if self.match_config else [],
            "match_time_sec": 0.0,
            "timer_display": "--:--",
            "timer_source": "video_fallback",
            "phase": "PRE-MATCH",
            "fps": 0.0,
            "avg_confidence": 0.0,
            "robots": {},
            "events": [],
            "frame_b64": None,
            "calibrated": self.h_matrix is not None,
        }

    def get_engine_info(self) -> dict[str, Any]:
        if self.tracker is None:
            model_name = SEASON_CFG.get("models", {}).get("robot_model", "best.pt")
            tracker_name = SEASON_CFG.get("models", {}).get("tracker_config", "bytetrack.yaml")
            self.tracker = TopCamBumperTracker(
                model_path=_resolve_resource(model_name),
                tracker_cfg=tracker_name,
                imgsz=int(SEASON_CFG.get("video_layout", {}).get("imgsz", 416)),
                top_crop_rel=float(SEASON_CFG.get("video_layout", {}).get("top_crop_rel", 0.75)),
                performance_mode=self.performance_mode,
            )
        return {
            "hardware": "CUDA GPU" if self.tracker.use_cuda else "CPU Mode",
            "model_loaded": self.tracker.model_available,
            "timer_class_detected": len(self.tracker.timer_cls_ids) > 0,
            "db_mode": "Cloud Firebase (מסונכרן)" if db.use_firebase else f"SQLite ({db.firebase_error or 'Fallback'})",
            "performance_mode": self.performance_mode,
            "calibrated": self.h_matrix is not None,
            "season": SEASON_CFG.get("season_name", "REBUILT 2026"),
        }

    async def broadcast(self, payload: dict[str, Any]):
        self.latest_snapshot = payload
        dead = []
        msg = json.dumps(payload)
        for ws in list(self.clients):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    def configure_match(self, match_id: int, cfg: dict[str, Any]):
        self.active_match_id = match_id
        self.match_config = cfg
        self.state = "configured"
        self.last_top_frame = None
        self.get_engine_info()
        assert self.tracker is not None
        self.tracker.id_mgr = type(self.tracker.id_mgr)()
        self.tracker.id_mgr.configure_slots(cfg["blue_teams"], cfg["red_teams"])
        self.tracker.cached_timer_bbox = None
        self.latest_snapshot = self._empty_snapshot()


session = SessionManager()


@app.get("/")
async def index():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/status")
async def api_status():
    return {
        "engine": session.get_engine_info(),
        "session_state": session.state,
        "active_match_id": session.active_match_id,
    }


@app.post("/api/settings/performance")
async def set_performance_mode(mode: str):
    if mode not in ("auto", "eco", "balanced", "high"):
        raise HTTPException(status_code=400, detail="Invalid performance mode")
    session.performance_mode = mode
    session.tracker = None
    return session.get_engine_info()


@app.post("/api/upload-video")
async def upload_video(file: UploadFile = File(...)):
    safe_name = os.path.basename(file.filename or "match_video.mp4")
    dest_path = UPLOADS_DIR / safe_name
    with open(dest_path, "wb") as out:
        shutil.copyfileobj(file.file, out)
    return {"video_source": str(dest_path)}


@app.post("/api/matches/configure")
async def configure_new_match(req: MatchConfigRequest):
    blue = [t.strip() for t in req.blue_teams if t.strip()]
    red = [t.strip() for t in req.red_teams if t.strip()]

    if len(blue) != 3 or len(red) != 3:
        raise HTTPException(status_code=400, detail="Exactly 3 Blue teams and 3 Red teams are required.")

    all_teams = blue + red
    if not all(t.isdigit() and 1 <= int(t) <= 99999 for t in all_teams):
        raise HTTPException(status_code=400, detail="All six team numbers must be valid numeric FRC team IDs.")

    if len(set(all_teams)) != 6:
        raise HTTPException(status_code=400, detail="Duplicate team numbers are not allowed in the same match.")

    if len(req.starting_positions) != 6:
        raise HTTPException(status_code=400, detail="All six starting positions must be assigned on the 2D field.")

    if session.task and not session.task.done():
        session.state = "idle"
        session.task.cancel()
        try:
            await session.task
        except Exception:
            pass

    match_id = db.create_match(
        match_number=req.match_number,
        event_name=req.event_name,
        season=req.season,
        video_source=req.video_source,
        blue_teams=blue,
        red_teams=red,
        starting_positions=req.starting_positions,
    )

    cfg = {
        "match_number": req.match_number,
        "event_name": req.event_name,
        "season": req.season,
        "video_source": req.video_source,
        "blue_teams": blue,
        "red_teams": red,
        "starting_positions": req.starting_positions,
    }
    session.configure_match(match_id, cfg)
    await session.broadcast(session.latest_snapshot)
    return {"match_id": match_id, "state": session.state}


def _open_video_source(video_source: str) -> cv2.VideoCapture:
    if str(video_source).isdigit():
        return cv2.VideoCapture(int(video_source))
    resolved = _resolve_resource(video_source) if not os.path.exists(video_source) else video_source
    return cv2.VideoCapture(resolved)


async def _run_cv_loop():
    assert session.match_config is not None
    assert session.active_match_id is not None
    assert session.tracker is not None

    cfg = session.match_config
    match_id = session.active_match_id
    tracker = session.tracker

    video_source = cfg["video_source"]
    cap = _open_video_source(video_source)
    if not cap.isOpened():
        db.update_match_status(match_id, status="error", processing_status="video_open_failed")
        session.state = "idle"
        await session.broadcast(
            {
                **session._empty_snapshot(),
                "state": "error",
                "error": f"Cannot open video source: {video_source}",
            }
        )
        return

    field_dims = SEASON_CFG.get("field_dimensions_meters", {})
    field_l = float(field_dims.get("length", 16.5))
    field_w = float(field_dims.get("width", 8.2))
    rules_cfg = SEASON_CFG.get("rules", {})
    auto_duration = float(rules_cfg.get("auto_duration_seconds", 15.0))
    teleop_duration = float(rules_cfg.get("teleop_duration_seconds", 135.0))
    foul_stay_limit = float(rules_cfg.get("foul_zone_stay_seconds", 3.0))

    zone_engine = ZoneEngine(SEASON_CFG.get("zones", {}))
    pinning_detector = PinningDetector(
        distance_threshold_meters=float(rules_cfg.get("pinning_distance_meters", 1.0)),
        max_allowed_seconds=foul_stay_limit,
    )
    timer_ocr = MatchTimerOCR(auto_duration=auto_duration, teleop_duration=teleop_duration)

    native_fps = cap.get(cv2.CAP_PROP_FPS)
    if not native_fps or native_fps <= 1.0 or native_fps > 120.0:
        native_fps = 30.0

    detect_every_n = max(2 if not tracker.use_cuda else 1, tracker.recommended_stride)
    db.update_match_status(match_id, status="running", processing_status="active")

    slot_meta: dict[int, dict[str, Any]] = {}
    all_six = [(i + 1, t, "blue") for i, t in enumerate(cfg["blue_teams"])] + [
        (i + 4, t, "red") for i, t in enumerate(cfg["red_teams"])
    ]
    for slot, team_num, alliance in all_six:
        sp = cfg["starting_positions"].get(str(slot), {"x": 2.2 if alliance == "blue" else 14.3, "y": 4.1})
        slot_meta[slot] = {
            "robot_slot": slot,
            "team_number": team_num,
            "alliance": alliance,
            "start_x": round(float(sp["x"]), 2),
            "start_y": round(float(sp["y"]), 2),
            "pos_x": round(float(sp["x"]), 2),
            "pos_y": round(float(sp["y"]), 2),
            "heading_deg": 0.0 if alliance == "blue" else 180.0,
            "auto_score_est": 0,
            "teleop_score_est": 0,
            "endgame_climb": False,
            "fouls_detected": 0,
            "distance_traveled_m": 0.0,
            "trajectory": [[round(float(sp["x"]), 2), round(float(sp["y"]), 2)]],
            "last_seen_time": 0.0,
            "active": False,
        }

    events_log: list[dict[str, Any]] = []
    protected_zone_entry: dict[str, float] = {}
    reported_zone_fouls: set[str] = set()

    start_wall = time.perf_counter()
    pause_offset = 0.0
    frame_idx = 0
    last_time = start_wall
    fps_smooth = 0.0
    last_dets: dict[int, dict] = {}
    ocr_interval = max(8, int(native_fps * 0.5))
    max_input_w = 960 if not tracker.use_cuda else 1280

    try:
        while session.state in ("running", "paused"):
            if session.state == "paused":
                p_start = time.perf_counter()
                await asyncio.sleep(0.1)
                pause_offset += time.perf_counter() - p_start
                continue

            ret, full_frame = cap.read()
            if not ret or full_frame is None:
                break

            if full_frame.shape[1] > max_input_w:
                new_h = max(1, int(full_frame.shape[0] * (max_input_w / full_frame.shape[1])))
                full_frame = cv2.resize(full_frame, (max_input_w, new_h), interpolation=cv2.INTER_AREA)

            frame_idx += 1
            target_video_time = frame_idx / native_fps
            elapsed_wall = (time.perf_counter() - start_wall) - pause_offset

            if elapsed_wall - target_video_time > (3.0 / native_fps):
                del full_frame
                continue

            if frame_idx % ocr_interval == 1:
                timer_crop, _ = await asyncio.to_thread(tracker.detect_timer_crop, full_frame)
                await asyncio.to_thread(timer_ocr.read_timer, timer_crop)
                del timer_crop

            if timer_ocr.last_elapsed_sec is not None:
                match_clock_sec = timer_ocr.last_elapsed_sec
                timer_display = timer_ocr.last_raw_text or f"{match_clock_sec:.1f}s"
                timer_source = "best.pt_timer"
                if match_clock_sec <= auto_duration:
                    phase = "AUTONOMOUS"
                elif match_clock_sec >= (auto_duration + teleop_duration - 20.0):
                    phase = "ENDGAME"
                else:
                    phase = "TELEOP"
            else:
                match_clock_sec = round(target_video_time, 1)
                timer_display = f"{match_clock_sec:.1f}s"
                timer_source = "video_fallback"
                phase = "AUTONOMOUS" if match_clock_sec <= auto_duration else "TELEOP"

            if (frame_idx % detect_every_n == 1) or session.last_top_frame is None:
                top_view, top_dets = await asyncio.to_thread(tracker.process_frame, full_frame)
                last_dets = top_dets
            else:
                top_view = tracker.crop_top_view(full_frame)
                top_dets = last_dets

            # שמירת last_top_frame באותה רזולוציה בדיוק שבה רץ המעקב (למניעת סטיית קנה מידה בכיול)
            session.last_top_frame = top_view.copy()

            now = time.perf_counter()
            dt = now - last_time
            last_time = now
            if dt > 0:
                inst = 1.0 / dt
                fps_smooth = inst if fps_smooth == 0.0 else (0.85 * fps_smooth + 0.15 * inst)

            th, tw = top_view.shape[:2]
            robot_positions_2d: dict[str, tuple[float, float]] = {}
            robot_alliances: dict[str, str] = {}
            confs = []

            for slot in range(1, 7):
                slot_meta[slot]["active"] = False

            for slot, info in top_dets.items():
                if slot not in slot_meta:
                    continue
                meta = slot_meta[slot]
                team_num = meta["team_number"]
                alliance = meta["alliance"]
                confs.append(float(info["conf"]))

                x1, y1, x2, y2 = info["bbox"]
                foot_x = (x1 + x2) * 0.5
                foot_y = y2

                if session.h_matrix is not None:
                    # התאמת קנה מידה אוטומטית אם רזולוציית הפריים שונה מרזולוציית הכיול
                    if session.calib_dims is not None and (tw != session.calib_dims[0] or th != session.calib_dims[1]):
                        scale_x = session.calib_dims[0] / max(1, tw)
                        scale_y = session.calib_dims[1] / max(1, th)
                        proj_x = foot_x * scale_x
                        proj_y = foot_y * scale_y
                    else:
                        proj_x = foot_x
                        proj_y = foot_y
                    px_2d, py_2d = pixel_to_field_2d(proj_x, proj_y, session.h_matrix, field_l, field_w)
                else:
                    px_2d = round((foot_x / max(1, tw)) * field_l, 2)
                    py_2d = round((foot_y / max(1, th)) * field_w, 2)

                dx = px_2d - meta["pos_x"]
                dy = py_2d - meta["pos_y"]
                step_dist = float(np.hypot(dx, dy))
                if 0.03 <= step_dist <= 1.8:
                    meta["distance_traveled_m"] += step_dist
                    meta["heading_deg"] = round(float(np.degrees(np.arctan2(dy, dx))), 1)

                meta["pos_x"] = px_2d
                meta["pos_y"] = py_2d
                meta["active"] = True
                meta["last_seen_time"] = round(match_clock_sec, 2)

                if not meta["trajectory"] or np.hypot(
                    px_2d - meta["trajectory"][-1][0], py_2d - meta["trajectory"][-1][1]
                ) >= 0.12:
                    meta["trajectory"].append([px_2d, py_2d])

                robot_positions_2d[team_num] = (px_2d, py_2d)
                robot_alliances[team_num] = alliance

                opp_zone = "red_protected_zone" if alliance == "blue" else "blue_protected_zone"
                if zone_engine.is_in_zone((px_2d, py_2d), opp_zone):
                    if team_num not in protected_zone_entry:
                        protected_zone_entry[team_num] = match_clock_sec
                    elif (
                        match_clock_sec - protected_zone_entry[team_num] >= foul_stay_limit
                        and team_num not in reported_zone_fouls
                    ):
                        reported_zone_fouls.add(team_num)
                        meta["fouls_detected"] += 1
                        events_log.append(
                            {
                                "timestamp_sec": round(match_clock_sec, 1),
                                "phase": phase,
                                "team_number": team_num,
                                "alliance": alliance,
                                "event_type": "Protected Zone Foul (CV Observed)",
                                "verified": False,
                            }
                        )
                else:
                    protected_zone_entry.pop(team_num, None)
                    reported_zone_fouls.discard(team_num)

            pin_fouls = pinning_detector.update(
                robot_positions_2d, current_time=match_clock_sec, robot_alliances=robot_alliances
            )
            for pf in pin_fouls:
                offender = pf["teams"][0]
                for s_id, m in slot_meta.items():
                    if m["team_number"] == offender:
                        m["fouls_detected"] += 1
                        events_log.append(
                            {
                                "timestamp_sec": pf["timestamp"],
                                "phase": phase,
                                "team_number": offender,
                                "alliance": m["alliance"],
                                "event_type": pf["type"],
                                "verified": False,
                            }
                        )

            vis = tracker.draw_view(top_view, top_dets, fps=fps_smooth)
            max_w = 640 if not tracker.use_cuda else 960
            if vis.shape[1] > max_w:
                new_h = max(1, int(vis.shape[0] * (max_w / vis.shape[1])))
                vis = cv2.resize(vis, (max_w, new_h), interpolation=cv2.INTER_AREA)
            jpeg_q = 60 if not tracker.use_cuda else 75
            ok, buf = cv2.imencode(".jpg", vis, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_q])
            frame_b64 = base64.b64encode(buf.tobytes()).decode("ascii") if ok else None

            payload = {
                "type": "telemetry",
                "state": session.state,
                "match_id": match_id,
                "match_number": cfg["match_number"],
                "blue_teams": cfg["blue_teams"],
                "red_teams": cfg["red_teams"],
                "match_time_sec": round(match_clock_sec, 1),
                "timer_display": timer_display,
                "timer_source": timer_source,
                "phase": phase,
                "fps": round(fps_smooth, 1),
                "avg_confidence": round(sum(confs) / len(confs), 2) if confs else 0.0,
                "robots": {str(k): v for k, v in slot_meta.items()},
                "events": events_log[-25:],
                "frame_b64": frame_b64,
                "calibrated": session.h_matrix is not None,
            }
            await session.broadcast(payload)

            del full_frame, top_view, vis, buf, frame_b64, payload
            if frame_idx % 40 == 0:
                gc.collect()

            wait_sec = target_video_time - ((time.perf_counter() - start_wall) - pause_offset)
            if wait_sec > 0:
                await asyncio.sleep(min(wait_sec, 0.2))
            else:
                await asyncio.sleep(0.01)

    except asyncio.CancelledError:
        pass
    except Exception as exc:
        traceback.print_exc()
        session.state = "idle"
        db.update_match_status(match_id, status="error", processing_status=str(exc)[:120])
        await session.broadcast(
            {
                **session.latest_snapshot,
                "state": "error",
                "error": str(exc),
            }
        )
    finally:
        cap.release()
        session.last_top_frame = None
        total_dur = max(1.0, frame_idx / native_fps)
        records = []
        for slot in range(1, 7):
            m = slot_meta[slot]
            m["avg_speed_mps"] = round(m["distance_traveled_m"] / total_dur, 2)
            records.append(m)

        db.save_match_results(match_id, records, events_log)
        if session.state != "error":
            session.state = "completed"
        await session.broadcast(
            {
                **session.latest_snapshot,
                "state": session.state,
                "robots": {str(k): v for k, v in slot_meta.items()},
                "events": events_log[-25:],
            }
        )
        gc.collect()


@app.post("/api/live/control")
async def live_control(action: str):
    if action == "start":
        if session.active_match_id is None or session.match_config is None:
            raise HTTPException(status_code=400, detail="Configure a match before starting.")
        if session.task and not session.task.done():
            session.state = "idle"
            session.task.cancel()
            try:
                await session.task
            except Exception:
                pass
        session.state = "running"
        session.task = asyncio.create_task(_run_cv_loop())
        return {"state": session.state}

    if action == "pause":
        if session.state == "running":
            session.state = "paused"
            await session.broadcast({**session.latest_snapshot, "state": "paused"})
        return {"state": session.state}

    if action == "resume":
        if session.state == "paused":
            session.state = "running"
            await session.broadcast({**session.latest_snapshot, "state": "running"})
        return {"state": session.state}

    if action == "stop":
        if session.state in ("running", "paused"):
            session.state = "stopping"
        return {"state": session.state}

    raise HTTPException(status_code=400, detail="Unknown control action")


@app.get("/api/calibration/sample-frame")
async def api_calibration_sample_frame(video_source: str = "input.mp4"):
    if session.last_top_frame is not None:
        frame = session.last_top_frame
    else:
        cap = _open_video_source(video_source)
        if not cap.isOpened():
            raise HTTPException(status_code=400, detail=f"Cannot open video source: {video_source}")
        ret, full_frame = cap.read()
        cap.release()
        if not ret or full_frame is None:
            raise HTTPException(status_code=400, detail="Failed to read frame from video.")

        session.get_engine_info()
        use_cuda = bool(session.tracker and session.tracker.use_cuda)
        max_input_w = 960 if not use_cuda else 1280
        if full_frame.shape[1] > max_input_w:
            new_h = max(1, int(full_frame.shape[0] * (max_input_w / full_frame.shape[1])))
            full_frame = cv2.resize(full_frame, (max_input_w, new_h), interpolation=cv2.INTER_AREA)

        top_rel = float(SEASON_CFG.get("video_layout", {}).get("top_crop_rel", 0.75))
        h = full_frame.shape[0]
        frame = full_frame[: max(1, int(h * top_rel)), :].copy()
        del full_frame

    h, w = frame.shape[:2]
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to encode calibration frame.")
    return {
        "width": w,
        "height": h,
        "frame_b64": base64.b64encode(buf.tobytes()).decode("ascii"),
    }


@app.post("/api/calibrate-homography")
async def api_calibrate_homography(req: HomographyCalibRequest):
    if len(req.image_points) != 4:
        raise HTTPException(status_code=400, detail="Exactly 4 image corner points are required.")
    field_dims = SEASON_CFG.get("field_dimensions_meters", {})
    fl = float(field_dims.get("length", 16.5))
    fw = float(field_dims.get("width", 8.2))
    real_corners = [[0.0, 0.0], [fl, 0.0], [fl, fw], [0.0, fw]]
    h = compute_homography(req.image_points, real_corners, out_json=str(HOMOGRAPHY_PATH))

    # שמירת רזולוציית התמונה שעליה בוצע הכיול כדי למנוע סטיית קנה מידה
    if req.image_width and req.image_height and HOMOGRAPHY_PATH.exists():
        try:
            with open(HOMOGRAPHY_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            saved["image_width"] = int(req.image_width)
            saved["image_height"] = int(req.image_height)
            with open(HOMOGRAPHY_PATH, "w", encoding="utf-8") as f:
                json.dump(saved, f, indent=4)
            session.calib_dims = (int(req.image_width), int(req.image_height))
        except Exception:
            pass

    session.h_matrix = h
    return {"calibrated": True}


@app.get("/api/dashboard")
async def api_dashboard():
    return db.get_dashboard_analytics()


@app.get("/api/matches/{match_id}")
async def api_match_detail(match_id: int):
    detail = db.get_match_detail(match_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Match not found")
    return detail


@app.post("/api/strategy")
async def api_strategy(req: StrategyRequest):
    analytics = db.get_dashboard_analytics()
    if req.question:
        return StrategyAdvisor.answer_question(
            req.question, req.our_alliance, req.our_teams, req.opp_teams, analytics
        )
    return StrategyAdvisor.build_match_strategy(
        req.our_alliance, req.our_teams, req.opp_teams, analytics
    )


@app.websocket("/ws/live")
async def ws_live(websocket: WebSocket):
    await websocket.accept()
    session.clients.add(websocket)
    try:
        await websocket.send_text(json.dumps(session.latest_snapshot))
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        session.clients.discard(websocket)
    except Exception:
        session.clients.discard(websocket)


if __name__ == "__main__":
    import uvicorn
    print("\n[SCOUTSOWRD READY] Open in browser: http://localhost:8000\n")
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)