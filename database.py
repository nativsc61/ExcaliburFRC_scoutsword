import json
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import firebase_admin
    from firebase_admin import credentials, firestore
    HAS_FIREBASE = True
except ImportError as _imp_err:
    firebase_admin = None  # type: ignore
    credentials = None  # type: ignore
    firestore = None  # type: ignore
    HAS_FIREBASE = False
    _FIREBASE_IMP_ERR = str(_imp_err)
else:
    _FIREBASE_IMP_ERR = ""

_BUNDLE_DIR = Path(
    os.environ.get("SCOUTSOWRD_BUNDLE_DIR")
    or getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)
)
_APP_DIR = Path(
    os.environ.get("SCOUTSOWRD_APP_DIR")
    or (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent)
)


class ScoutingDatabase:
    def __init__(self, sqlite_path: str = "scouting_data.db"):
        p = Path(sqlite_path)
        self.sqlite_path = str(p if p.is_absolute() else (_APP_DIR / p))
        self.fb_db: Any = None
        self.use_firebase = False
        self.firebase_error: str | None = None

        key_candidates = [_APP_DIR / "firebase_key.json", _BUNDLE_DIR / "firebase_key.json"]
        key_path = next((k for k in key_candidates if k.exists()), None)

        if not HAS_FIREBASE:
            self.firebase_error = f"ספריית firebase_admin חסרה ({_FIREBASE_IMP_ERR})"
        elif key_path is None:
            self.firebase_error = f"קובץ מפתח חסר ({_BUNDLE_DIR})"
        else:
            try:
                if not firebase_admin._apps:  # type: ignore
                    cred = credentials.Certificate(str(key_path))  # type: ignore
                    firebase_admin.initialize_app(cred)  # type: ignore
                self.fb_db = firestore.client()  # type: ignore
                # בדיקת חיבור אמיתית מול Firestore
                list(self.fb_db.collections())
                self.use_firebase = True
            except Exception as exc:
                self.use_firebase = False
                self.firebase_error = str(exc)

        if not self.use_firebase:
            self._init_sqlite()

    def _sqlite_connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_sqlite(self):
        with self._sqlite_connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS matches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_number TEXT NOT NULL,
                    event_name TEXT DEFAULT '',
                    season TEXT DEFAULT 'REBUILT 2026',
                    video_source TEXT DEFAULT '',
                    blue_teams_json TEXT NOT NULL,
                    red_teams_json TEXT NOT NULL,
                    starting_positions_json TEXT NOT NULL,
                    match_date TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'configured',
                    processing_status TEXT NOT NULL DEFAULT 'pending',
                    verification_status TEXT NOT NULL DEFAULT 'unverified_cv',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS match_robot_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id INTEGER NOT NULL,
                    robot_slot INTEGER NOT NULL,
                    team_number TEXT NOT NULL,
                    alliance TEXT NOT NULL,
                    start_x REAL DEFAULT 0.0,
                    start_y REAL DEFAULT 0.0,
                    auto_score_est INTEGER DEFAULT 0,
                    teleop_score_est INTEGER DEFAULT 0,
                    endgame_climb INTEGER DEFAULT 0,
                    fouls_detected INTEGER DEFAULT 0,
                    distance_traveled_m REAL DEFAULT 0.0,
                    avg_speed_mps REAL DEFAULT 0.0,
                    trajectory_json TEXT DEFAULT '[]'
                );
                CREATE TABLE IF NOT EXISTS scouting_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id INTEGER NOT NULL,
                    timestamp_sec REAL NOT NULL,
                    phase TEXT NOT NULL,
                    team_number TEXT NOT NULL,
                    alliance TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    verified INTEGER DEFAULT 0
                );
                """
            )
            conn.commit()

    def create_match(
        self,
        match_number: str,
        event_name: str,
        season: str,
        video_source: str,
        blue_teams: list[str],
        red_teams: list[str],
        starting_positions: dict[str, dict[str, float]],
    ) -> int:
        now_iso = datetime.now().strftime("%Y-%m-%d %H:%M")
        if self.use_firebase:
            match_id = int(datetime.now().timestamp() * 1000)
            doc_data = {
                "id": match_id,
                "match_number": match_number,
                "event_name": event_name,
                "season": season,
                "video_source": video_source,
                "blue_teams": blue_teams,
                "red_teams": red_teams,
                "starting_positions": starting_positions,
                "match_date": now_iso,
                "status": "configured",
                "processing_status": "ready",
                "verification_status": "unverified_cv",
                "created_at": now_iso,
                "robots": [],
                "events": [],
            }
            self.fb_db.collection("matches").document(str(match_id)).set(doc_data)
            return match_id

        with self._sqlite_connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO matches (
                    match_number, event_name, season, video_source,
                    blue_teams_json, red_teams_json, starting_positions_json,
                    match_date, status, processing_status, verification_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'configured', 'ready', 'unverified_cv', ?)
                """,
                (
                    match_number,
                    event_name,
                    season,
                    video_source,
                    json.dumps(blue_teams),
                    json.dumps(red_teams),
                    json.dumps(starting_positions),
                    now_iso,
                    now_iso,
                ),
            )
            conn.commit()
            return int(cur.lastrowid or 0)

    def update_match_status(self, match_id: int, status: str, processing_status: str):
        if self.use_firebase:
            self.fb_db.collection("matches").document(str(match_id)).update(
                {"status": status, "processing_status": processing_status}
            )
            return
        with self._sqlite_connect() as conn:
            conn.execute(
                "UPDATE matches SET status = ?, processing_status = ? WHERE id = ?",
                (status, processing_status, match_id),
            )
            conn.commit()

    def save_match_results(
        self,
        match_id: int,
        robot_records: list[dict[str, Any]],
        events: list[dict[str, Any]],
    ):
        clean_robots = []
        for rec in robot_records:
            clean_robots.append(
                {
                    "robot_slot": int(rec["robot_slot"]),
                    "team_number": str(rec["team_number"]),
                    "alliance": str(rec["alliance"]),
                    "start_x": float(rec.get("start_x", 0.0)),
                    "start_y": float(rec.get("start_y", 0.0)),
                    "auto_score_est": int(rec.get("auto_score_est", 0)),
                    "teleop_score_est": int(rec.get("teleop_score_est", 0)),
                    "endgame_climb": 1 if rec.get("endgame_climb", False) else 0,
                    "fouls_detected": int(rec.get("fouls_detected", 0)),
                    "distance_traveled_m": round(float(rec.get("distance_traveled_m", 0.0)), 2),
                    "avg_speed_mps": round(float(rec.get("avg_speed_mps", 0.0)), 2),
                    "trajectory": rec.get("trajectory", [])[-400:],
                }
            )

        clean_events = [
            {
                "timestamp_sec": float(ev.get("timestamp_sec", 0.0)),
                "phase": str(ev.get("phase", "TELEOP")),
                "team_number": str(ev.get("team_number", "")),
                "alliance": str(ev.get("alliance", "")),
                "event_type": str(ev.get("event_type", "")),
                "verified": 1 if ev.get("verified", False) else 0,
            }
            for ev in events
        ]

        if self.use_firebase:
            self.fb_db.collection("matches").document(str(match_id)).update(
                {
                    "robots": clean_robots,
                    "events": clean_events,
                    "status": "completed",
                    "processing_status": "completed",
                }
            )
            return

        with self._sqlite_connect() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM match_robot_stats WHERE match_id = ?", (match_id,))
            cur.execute("DELETE FROM scouting_events WHERE match_id = ?", (match_id,))
            for rec in clean_robots:
                cur.execute(
                    """
                    INSERT INTO match_robot_stats (
                        match_id, robot_slot, team_number, alliance,
                        start_x, start_y, auto_score_est, teleop_score_est,
                        endgame_climb, fouls_detected, distance_traveled_m,
                        avg_speed_mps, trajectory_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        match_id,
                        rec["robot_slot"],
                        rec["team_number"],
                        rec["alliance"],
                        rec["start_x"],
                        rec["start_y"],
                        rec["auto_score_est"],
                        rec["teleop_score_est"],
                        rec["endgame_climb"],
                        rec["fouls_detected"],
                        rec["distance_traveled_m"],
                        rec["avg_speed_mps"],
                        json.dumps(rec["trajectory"]),
                    ),
                )
            for ev in clean_events:
                cur.execute(
                    """
                    INSERT INTO scouting_events (
                        match_id, timestamp_sec, phase, team_number, alliance, event_type, verified
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        match_id,
                        ev["timestamp_sec"],
                        ev["phase"],
                        ev["team_number"],
                        ev["alliance"],
                        ev["event_type"],
                        ev["verified"],
                    ),
                )
            cur.execute(
                "UPDATE matches SET status = 'completed', processing_status = 'completed' WHERE id = ?",
                (match_id,),
            )
            conn.commit()

    def get_dashboard_analytics(self) -> dict[str, Any]:
        matches: list[dict[str, Any]] = []
        stats_rows: list[dict[str, Any]] = []
        ev_count = 0

        if self.use_firebase:
            docs = self.fb_db.collection("matches").order_by("id", direction=firestore.Query.DESCENDING).stream()  # type: ignore
            for d in docs:
                r = d.to_dict() or {}
                matches.append(
                    {
                        "id": r.get("id"),
                        "match_number": r.get("match_number", ""),
                        "event_name": r.get("event_name") or "Unassigned Event",
                        "season": r.get("season", "REBUILT 2026"),
                        "blue_teams": r.get("blue_teams", []),
                        "red_teams": r.get("red_teams", []),
                        "match_date": r.get("match_date", ""),
                        "status": r.get("status", ""),
                        "processing_status": r.get("processing_status", ""),
                        "verification_status": r.get("verification_status", ""),
                    }
                )
                stats_rows.extend(r.get("robots", []))
                ev_count += len(r.get("events", []))
        else:
            with self._sqlite_connect() as conn:
                matches_rows = [dict(r) for r in conn.execute("SELECT * FROM matches ORDER BY id DESC").fetchall()]
                stats_rows = [dict(r) for r in conn.execute("SELECT * FROM match_robot_stats").fetchall()]
                ev_count = int(conn.execute("SELECT COUNT(*) AS c FROM scouting_events").fetchone()["c"])
            for r in matches_rows:
                matches.append(
                    {
                        "id": r["id"],
                        "match_number": r["match_number"],
                        "event_name": r["event_name"] or "Unassigned Event",
                        "season": r["season"],
                        "blue_teams": json.loads(r["blue_teams_json"]),
                        "red_teams": json.loads(r["red_teams_json"]),
                        "match_date": r["match_date"],
                        "status": r["status"],
                        "processing_status": r["processing_status"],
                        "verification_status": r["verification_status"],
                    }
                )

        team_agg: dict[str, dict[str, Any]] = {}
        for s in stats_rows:
            tn = str(s["team_number"])
            if tn not in team_agg:
                team_agg[tn] = {
                    "team_number": tn,
                    "matches_played": 0,
                    "total_distance_m": 0.0,
                    "total_speed_mps": 0.0,
                    "total_fouls": 0,
                    "total_auto_est": 0,
                    "total_teleop_est": 0,
                    "climbs": 0,
                }
            t = team_agg[tn]
            t["matches_played"] += 1
            t["total_distance_m"] += float(s.get("distance_traveled_m") or 0.0)
            t["total_speed_mps"] += float(s.get("avg_speed_mps") or 0.0)
            t["total_fouls"] += int(s.get("fouls_detected") or 0)
            t["total_auto_est"] += int(s.get("auto_score_est") or 0)
            t["total_teleop_est"] += int(s.get("teleop_score_est") or 0)
            t["climbs"] += int(s.get("endgame_climb") or 0)

        teams_summary = []
        for tn, t in sorted(team_agg.items(), key=lambda item: int(item[0]) if item[0].isdigit() else 99999):
            mp = max(1, t["matches_played"])
            avg_dist = round(t["total_distance_m"] / mp, 2)
            avg_spd = round(t["total_speed_mps"] / mp, 2)
            avg_fouls = round(t["total_fouls"] / mp, 2)
            consistency = max(0, min(100, int(round(100 - (avg_fouls * 15)))))
            teams_summary.append(
                {
                    "team_number": tn,
                    "matches_played": t["matches_played"],
                    "avg_distance_m": avg_dist,
                    "avg_speed_mps": avg_spd,
                    "avg_fouls": avg_fouls,
                    "total_fouls": t["total_fouls"],
                    "avg_auto_est": round(t["total_auto_est"] / mp, 1),
                    "avg_teleop_est": round(t["total_teleop_est"] / mp, 1),
                    "climb_rate_pct": round((t["climbs"] / mp) * 100, 1),
                    "consistency_pct": consistency,
                }
            )

        latest_event = matches[0]["event_name"] if matches else None
        event_match_count = (
            sum(1 for m in matches if m["event_name"] == latest_event) if latest_event else 0
        )

        return {
            "total_matches_recorded": len(matches),
            "total_teams_analyzed": len(teams_summary),
            "total_robots_tracked": len(stats_rows),
            "total_scouting_events": ev_count,
            "current_event_name": latest_event or "No Event Recorded",
            "matches_in_current_event": event_match_count,
            "matches": matches,
            "teams": teams_summary,
        }

    def get_match_detail(self, match_id: int) -> dict[str, Any] | None:
        if self.use_firebase:
            doc = self.fb_db.collection("matches").document(str(match_id)).get()
            if not doc.exists:
                return None
            return doc.to_dict()

        with self._sqlite_connect() as conn:
            m = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
            if not m:
                return None
            m_dict = dict(m)
            robots = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM match_robot_stats WHERE match_id = ? ORDER BY robot_slot ASC",
                    (match_id,),
                ).fetchall()
            ]
            events = [
                dict(e)
                for e in conn.execute(
                    "SELECT * FROM scouting_events WHERE match_id = ? ORDER BY timestamp_sec ASC",
                    (match_id,),
                ).fetchall()
            ]

        for rb in robots:
            rb["trajectory"] = json.loads(rb.pop("trajectory_json", "[]"))

        return {
            "id": m_dict["id"],
            "match_number": m_dict["match_number"],
            "event_name": m_dict["event_name"],
            "season": m_dict["season"],
            "blue_teams": json.loads(m_dict["blue_teams_json"]),
            "red_teams": json.loads(m_dict["red_teams_json"]),
            "starting_positions": json.loads(m_dict["starting_positions_json"]),
            "match_date": m_dict["match_date"],
            "status": m_dict["status"],
            "verification_status": m_dict["verification_status"],
            "robots": robots,
            "events": events,
        }