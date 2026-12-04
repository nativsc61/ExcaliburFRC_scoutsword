import json
import sqlite3
from datetime import datetime
from typing import Any


class ScoutingDatabase:
    def __init__(self, db_path: str = "scouting_data.db"):
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS matches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_number TEXT NOT NULL,
                    event_name TEXT DEFAULT '',
                    season TEXT DEFAULT 'REBUILT 2026',
                    video_source TEXT DEFAULT '',
                    match_date TEXT NOT NULL,
                    status TEXT DEFAULT 'configured',
                    processing_status TEXT DEFAULT 'idle',
                    verification_status TEXT DEFAULT 'unverified',
                    blue_teams TEXT NOT NULL,
                    red_teams TEXT NOT NULL,
                    starting_positions TEXT DEFAULT '{}',
                    blue_verified_score INTEGER DEFAULT NULL,
                    red_verified_score INTEGER DEFAULT NULL,
                    summary_json TEXT DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS match_robot_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id INTEGER NOT NULL,
                    robot_slot INTEGER NOT NULL,
                    team_number TEXT NOT NULL,
                    alliance TEXT NOT NULL,
                    start_x REAL,
                    start_y REAL,
                    auto_score_est INTEGER DEFAULT 0,
                    teleop_score_est INTEGER DEFAULT 0,
                    endgame_climb INTEGER DEFAULT 0,
                    fouls_detected INTEGER DEFAULT 0,
                    distance_traveled_m REAL DEFAULT 0.0,
                    avg_speed_mps REAL DEFAULT 0.0,
                    zone_time_json TEXT DEFAULT '{}',
                    trajectory_json TEXT DEFAULT '[]',
                    FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS match_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id INTEGER NOT NULL,
                    timestamp_sec REAL NOT NULL,
                    phase TEXT NOT NULL,
                    team_number TEXT NOT NULL,
                    alliance TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    verified INTEGER DEFAULT 0,
                    details_json TEXT DEFAULT '{}',
                    FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
                );
                """
            )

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
        m_num = match_number.strip()
        b_json = json.dumps(blue_teams)
        r_json = json.dumps(red_teams)
        sp_json = json.dumps(starting_positions)

        with self._connect() as conn:
            existing = conn.execute(
                """
                SELECT id FROM matches
                WHERE match_number = ? AND blue_teams = ? AND red_teams = ?
                  AND (status != 'completed' OR match_date = ?)
                ORDER BY id DESC LIMIT 1
                """,
                (m_num, b_json, r_json, now_iso),
            ).fetchone()

            if existing:
                mid = int(existing["id"])
                conn.execute(
                    """
                    UPDATE matches
                    SET event_name = ?, season = ?, video_source = ?, match_date = ?,
                        status = 'ready', processing_status = 'ready', starting_positions = ?
                    WHERE id = ?
                    """,
                    (event_name.strip(), season.strip(), video_source.strip(), now_iso, sp_json, mid),
                )
                return mid

            cur = conn.execute(
                """
                INSERT INTO matches (
                    match_number, event_name, season, video_source, match_date,
                    status, processing_status, verification_status,
                    blue_teams, red_teams, starting_positions
                ) VALUES (?, ?, ?, ?, ?, 'ready', 'ready', 'cv_unverified', ?, ?, ?)
                """,
                (
                    m_num,
                    event_name.strip(),
                    season.strip(),
                    video_source.strip(),
                    now_iso,
                    b_json,
                    r_json,
                    sp_json,
                ),
            )
            return int(cur.lastrowid)

    def update_match_status(
        self,
        match_id: int,
        status: str | None = None,
        processing_status: str | None = None,
        verification_status: str | None = None,
        summary_json: dict[str, Any] | None = None,
    ):
        fields = []
        vals = []
        if status is not None:
            fields.append("status = ?")
            vals.append(status)
        if processing_status is not None:
            fields.append("processing_status = ?")
            vals.append(processing_status)
        if verification_status is not None:
            fields.append("verification_status = ?")
            vals.append(verification_status)
        if summary_json is not None:
            fields.append("summary_json = ?")
            vals.append(json.dumps(summary_json))
        if not fields:
            return
        vals.append(match_id)
        with self._connect() as conn:
            conn.execute(f"UPDATE matches SET {', '.join(fields)} WHERE id = ?", vals)

    def save_match_results(
        self,
        match_id: int,
        robot_records: list[dict[str, Any]],
        events: list[dict[str, Any]],
    ):
        with self._connect() as conn:
            conn.execute("DELETE FROM match_robot_stats WHERE match_id = ?", (match_id,))
            conn.execute("DELETE FROM match_events WHERE match_id = ?", (match_id,))

            for rec in robot_records:
                conn.execute(
                    """
                    INSERT INTO match_robot_stats (
                        match_id, robot_slot, team_number, alliance,
                        start_x, start_y, auto_score_est, teleop_score_est,
                        endgame_climb, fouls_detected, distance_traveled_m,
                        avg_speed_mps, zone_time_json, trajectory_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        match_id,
                        rec["robot_slot"],
                        rec["team_number"],
                        rec["alliance"],
                        rec.get("start_x"),
                        rec.get("start_y"),
                        rec.get("auto_score_est", 0),
                        rec.get("teleop_score_est", 0),
                        int(bool(rec.get("endgame_climb", False))),
                        rec.get("fouls_detected", 0),
                        round(float(rec.get("distance_traveled_m", 0.0)), 2),
                        round(float(rec.get("avg_speed_mps", 0.0)), 2),
                        json.dumps(rec.get("zone_time", {})),
                        json.dumps(rec.get("trajectory", [])),
                    ),
                )

            for ev in events:
                conn.execute(
                    """
                    INSERT INTO match_events (
                        match_id, timestamp_sec, phase, team_number,
                        alliance, event_type, verified, details_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        match_id,
                        float(ev["timestamp_sec"]),
                        ev["phase"],
                        ev["team_number"],
                        ev["alliance"],
                        ev["event_type"],
                        int(bool(ev.get("verified", False))),
                        json.dumps(ev.get("details", {})),
                    ),
                )

            conn.execute(
                """
                UPDATE matches
                SET status = 'completed',
                    processing_status = 'saved',
                    verification_status = 'cv_observed_unverified'
                WHERE id = ?
                """,
                (match_id,),
            )

    def list_matches(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM matches ORDER BY id DESC"
            ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["blue_teams"] = json.loads(item["blue_teams"])
            item["red_teams"] = json.loads(item["red_teams"])
            item["starting_positions"] = json.loads(item["starting_positions"] or "{}")
            item["summary_json"] = json.loads(item["summary_json"] or "{}")
            out.append(item)
        return out

    def get_match_detail(self, match_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            m = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
            if not m:
                return None
            robots = conn.execute(
                "SELECT * FROM match_robot_stats WHERE match_id = ? ORDER BY robot_slot ASC",
                (match_id,),
            ).fetchall()
            events = conn.execute(
                "SELECT * FROM match_events WHERE match_id = ? ORDER BY timestamp_sec ASC",
                (match_id,),
            ).fetchall()

        match_dict = dict(m)
        match_dict["blue_teams"] = json.loads(match_dict["blue_teams"])
        match_dict["red_teams"] = json.loads(match_dict["red_teams"])
        match_dict["starting_positions"] = json.loads(match_dict["starting_positions"] or "{}")
        match_dict["summary_json"] = json.loads(match_dict["summary_json"] or "{}")

        robot_list = []
        for r in robots:
            rd = dict(r)
            rd["zone_time"] = json.loads(rd.pop("zone_time_json") or "{}")
            rd["trajectory"] = json.loads(rd.pop("trajectory_json") or "[]")
            robot_list.append(rd)

        event_list = []
        for e in events:
            ed = dict(e)
            ed["details"] = json.loads(ed.pop("details_json") or "{}")
            event_list.append(ed)

        match_dict["robots"] = robot_list
        match_dict["events"] = event_list
        return match_dict

    def get_dashboard_analytics(self) -> dict[str, Any]:
        matches = self.list_matches()
        completed = [m for m in matches if m["status"] == "completed"]

        with self._connect() as conn:
            robot_rows = conn.execute(
                """
                SELECT mrs.*, m.match_number, m.event_name, m.match_date
                FROM match_robot_stats mrs
                JOIN matches m ON m.id = mrs.match_id
                WHERE m.status = 'completed'
                ORDER BY m.id ASC
                """
            ).fetchall()
            event_count = conn.execute("SELECT COUNT(*) FROM match_events").fetchone()[0]

        team_agg: dict[str, dict[str, Any]] = {}
        for r in robot_rows:
            t = r["team_number"]
            if t not in team_agg:
                team_agg[t] = {
                    "team_number": t,
                    "matches_played": 0,
                    "total_auto_est": 0,
                    "total_teleop_est": 0,
                    "total_fouls": 0,
                    "total_distance_m": 0.0,
                    "climbs": 0,
                    "speeds": [],
                    "match_history": [],
                }
            agg = team_agg[t]
            agg["matches_played"] += 1
            agg["total_auto_est"] += int(r["auto_score_est"] or 0)
            agg["total_teleop_est"] += int(r["teleop_score_est"] or 0)
            agg["total_fouls"] += int(r["fouls_detected"] or 0)
            agg["total_distance_m"] += float(r["distance_traveled_m"] or 0.0)
            agg["climbs"] += int(r["endgame_climb"] or 0)
            agg["speeds"].append(float(r["avg_speed_mps"] or 0.0))
            agg["match_history"].append(
                {
                    "match_number": r["match_number"],
                    "alliance": r["alliance"],
                    "distance_m": float(r["distance_traveled_m"] or 0.0),
                    "fouls": int(r["fouls_detected"] or 0),
                    "auto_est": int(r["auto_score_est"] or 0),
                    "teleop_est": int(r["teleop_score_est"] or 0),
                }
            )

        teams_summary = []
        for t, agg in team_agg.items():
            mp = max(1, agg["matches_played"])
            avg_dist = agg["total_distance_m"] / mp
            avg_spd = sum(agg["speeds"]) / mp
            consistency = max(0.0, min(100.0, 100.0 - (agg["total_fouls"] / mp) * 15.0))
            teams_summary.append(
                {
                    "team_number": t,
                    "matches_played": agg["matches_played"],
                    "avg_auto_est": round(agg["total_auto_est"] / mp, 2),
                    "avg_teleop_est": round(agg["total_teleop_est"] / mp, 2),
                    "avg_fouls": round(agg["total_fouls"] / mp, 2),
                    "avg_distance_m": round(avg_dist, 2),
                    "avg_speed_mps": round(avg_spd, 2),
                    "climb_rate_pct": round((agg["climbs"] / mp) * 100.0, 1),
                    "consistency_pct": round(consistency, 1),
                    "match_history": agg["match_history"],
                }
            )

        teams_summary.sort(key=lambda x: (-x["matches_played"], -x["avg_distance_m"]))

        latest_event = completed[0]["event_name"] if completed else ""
        current_event_matches = (
            [m for m in completed if m["event_name"] == latest_event]
            if latest_event
            else completed
        )

        return {
            "total_matches_recorded": len(completed),
            "total_teams_analyzed": len(teams_summary),
            "total_robots_tracked": len(robot_rows),
            "total_scouting_events": int(event_count),
            "matches_in_current_event": len(current_event_matches),
            "latest_match": completed[0] if completed else None,
            "matches": completed,
            "teams": teams_summary,
        }