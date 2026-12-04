import math
from typing import Any
import cv2
import numpy as np


class ZoneEngine:
    def __init__(self, zones_config: dict[str, list[list[float]]]):
        self.zones: dict[str, np.ndarray] = {}
        for zone_name, pts in zones_config.items():
            self.zones[zone_name] = np.array(pts, dtype=np.float32)

    def is_in_zone(self, point_2d: tuple[float, float], zone_name: str) -> bool:
        if zone_name not in self.zones:
            return False
        res = cv2.pointPolygonTest(self.zones[zone_name], (float(point_2d[0]), float(point_2d[1])), False)
        return res >= 0


class PinningDetector:
    def __init__(self, distance_threshold_meters: float = 1.0, max_allowed_seconds: float = 3.0):
        self.dist_threshold = distance_threshold_meters
        self.max_seconds = max_allowed_seconds
        self.active_pins: dict[tuple[str, str], float] = {}
        self.reported_pins: set[tuple[str, str]] = set()

    def update(
        self,
        robot_positions: dict[str, tuple[float, float]],
        current_time: float,
        robot_alliances: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        fouls_detected = []
        teams = list(robot_positions.keys())

        for i in range(len(teams)):
            for j in range(i + 1, len(teams)):
                team_a, team_b = teams[i], teams[j]
                if robot_alliances:
                    all_a = robot_alliances.get(team_a, "unknown")
                    all_b = robot_alliances.get(team_b, "unknown")
                    if all_a == all_b and all_a != "unknown":
                        continue

                pos_a = np.array(robot_positions[team_a], dtype=np.float32)
                pos_b = np.array(robot_positions[team_b], dtype=np.float32)
                dist = float(np.linalg.norm(pos_a - pos_b))
                pair_key = tuple(sorted([team_a, team_b]))

                if dist <= self.dist_threshold:
                    if pair_key not in self.active_pins:
                        self.active_pins[pair_key] = current_time
                    else:
                        duration = current_time - self.active_pins[pair_key]
                        if duration >= self.max_seconds and pair_key not in self.reported_pins:
                            self.reported_pins.add(pair_key)
                            fouls_detected.append(
                                {
                                    "type": "Pinning Foul (CV Observed)",
                                    "teams": pair_key,
                                    "duration_sec": round(duration, 2),
                                    "timestamp": round(current_time, 2),
                                }
                            )
                else:
                    self.active_pins.pop(pair_key, None)
                    self.reported_pins.discard(pair_key)

        return fouls_detected


class StrategyAdvisor:
    """
    מנוע אסטרטגיה מבוסס ראיות מתוך נתוני סקאוטינג שמורים בלבד.
    מפריד במפורש בין: נתונים מאומתים, תצפיות CV, הערכות סטטיסטיות וחוסר בנתונים.
    """

    @staticmethod
    def build_match_strategy(
        our_alliance: str,
        our_teams: list[str],
        opp_teams: list[str],
        analytics: dict[str, Any],
    ) -> dict[str, Any]:
        team_lookup = {t["team_number"]: t for t in analytics.get("teams", [])}
        our_profiles = [team_lookup.get(t) for t in our_teams]
        opp_profiles = [team_lookup.get(t) for t in opp_teams]

        known_ours = [p for p in our_profiles if p is not None]
        known_opps = [p for p in opp_profiles if p is not None]

        if not known_ours and not known_opps:
            return {
                "has_sufficient_data": False,
                "epistemic_label": "Insufficient Historical Data",
                "summary": "No completed matches exist in the local database for these teams yet. Record at least one match to generate evidence-based recommendations.",
                "roles": [],
                "auto_strategy": "Insufficient scouting evidence to recommend a specific autonomous path.",
                "teleop_strategy": "Insufficient scouting evidence to assign cycle vs. defense splits.",
                "opponent_weaknesses": [],
                "threats": [],
                "synergy": "Baseline 2-scorer / 1-support structure until empirical data is collected.",
                "expected_performance": {
                    "confidence": "Low (0 recorded matches for matchup)",
                    "note": "Estimates require prior recorded matches.",
                },
                "field_overlays": [],
                "field_paths": [],
            }

        sorted_ours = sorted(
            [p for p in known_ours],
            key=lambda x: (x["avg_auto_est"] + x["avg_teleop_est"], x["avg_distance_m"]),
            reverse=True,
        )

        roles = []
        overlays = []
        paths = []
        is_blue = our_alliance.lower() == "blue"
        colors = ["#F3D674", "#38BDF8", "#34D399"]

        for idx, t in enumerate(our_teams):
            prof = team_lookup.get(t)
            color = colors[idx % len(colors)]
            start_x = 2.4 if is_blue else 14.1
            start_y = 2.0 + idx * 2.1

            if not prof:
                role = "Adaptive / Flex Support (Unscouted)"
                rationale = f"Team {t} has 0 recorded matches in the local database."
                ev_type = "Insufficient Data"
            elif prof["avg_fouls"] >= 1.5:
                role = "Controlled Cycle / Zone Anchor"
                rationale = f"CV tracking recorded {prof['avg_fouls']} fouls/match and {prof['avg_distance_m']}m avg travel; prioritize clean scoring lanes to avoid protected-zone penalties."
                ev_type = "CV Observation + Statistical Estimate"
            elif sorted_ours and prof["team_number"] == sorted_ours[0]["team_number"]:
                role = "Primary Scorer & Auto Lead"
                rationale = f"Highest observed mobility ({prof['avg_distance_m']}m/match, {prof['avg_speed_mps']} m/s) and {prof['consistency_pct']}% discipline rating across {prof['matches_played']} match(es)."
                ev_type = "CV Observation + Statistical Estimate"
            elif idx == len(our_teams) - 1 and prof["avg_speed_mps"] >= 1.2:
                role = "Midfield Disruptor / Defender"
                rationale = f"High average speed ({prof['avg_speed_mps']} m/s) enables rapid midfield interception without over-committing into opponent protected zones."
                ev_type = "CV Observation + Statistical Estimate"
            else:
                role = "Secondary Cycle Scorer"
                rationale = f"Consistent coverage ({prof['avg_distance_m']}m/match) across {prof['matches_played']} recorded match(es)."
                ev_type = "CV Observation + Statistical Estimate"

            roles.append(
                {
                    "team_number": t,
                    "role": role,
                    "evidence_type": ev_type,
                    "rationale": rationale,
                }
            )

            # בניית נקודות ציון למסלול טקטי על המגרש (Auto -> Midfield -> Scoring/Defense)
            if "Defender" in role:
                waypoints = [
                    [start_x, start_y],
                    [8.25, start_y],
                    [8.25, 2.2],
                    [8.25, 6.0],
                ]
            elif "Primary" in role:
                score_x = 1.8 if is_blue else 14.7
                mid_x = 7.4 if is_blue else 9.1
                waypoints = [
                    [start_x, start_y],
                    [score_x, 2.5],
                    [mid_x, 2.2],
                    [score_x, 3.8],
                ]
            else:
                score_x = 2.1 if is_blue else 14.4
                mid_x = 6.8 if is_blue else 9.7
                waypoints = [
                    [start_x, start_y],
                    [score_x, 5.5],
                    [mid_x, 6.0],
                    [score_x, 4.5],
                ]

            paths.append(
                {
                    "team_number": t,
                    "role": role,
                    "color": color,
                    "waypoints": waypoints,
                }
            )

            end_pt = waypoints[-1]
            overlays.append(
                {
                    "type": "offensive_zone" if "Scorer" in role else "defensive_zone",
                    "team_number": t,
                    "x": end_pt[0],
                    "y": end_pt[1],
                    "radius": 1.15,
                    "label": f"#{t}: {role}",
                    "explanation": rationale,
                }
            )

        weaknesses = []
        threats = []
        for opp in known_opps:
            if opp["avg_fouls"] >= 1.0:
                weaknesses.append(
                    f"Team {opp['team_number']} averages {opp['avg_fouls']} CV-observed fouls/match — baiting contact near protected zones may draw penalties."
                )
            if opp["avg_distance_m"] < 18.0:
                weaknesses.append(
                    f"Team {opp['team_number']} showed low field coverage ({opp['avg_distance_m']}m/match) — potential mobility bottleneck."
                )
            if opp["avg_distance_m"] >= 35.0 or opp["avg_speed_mps"] >= 1.5:
                threats.append(
                    f"Team {opp['team_number']} exhibits high field pace ({opp['avg_speed_mps']} m/s, {opp['avg_distance_m']}m/match) — primary opponent cycle threat."
                )

        if not weaknesses:
            weaknesses.append("No major disciplinary or mobility weaknesses detected in stored CV records.")
        if not threats:
            threats.append("Opponent teams show moderate pace based on available CV history.")

        total_our_est = sum(p["avg_auto_est"] + p["avg_teleop_est"] for p in known_ours)
        total_opp_est = sum(p["avg_auto_est"] + p["avg_teleop_est"] for p in known_opps)

        return {
            "has_sufficient_data": True,
            "epistemic_label": "CV Observations & Statistical Estimates",
            "summary": f"Analysis built from {analytics.get('total_matches_recorded', 0)} stored match(es). Distinguishes CV movement telemetry from unverified score estimates.",
            "roles": roles,
            "auto_strategy": f"Deploy {sorted_ours[0]['team_number'] if sorted_ours else our_teams[0]} on the primary scoring lane during the first 15s while keeping outer lanes clear of cross-field collisions.",
            "teleop_strategy": "Maintain staggered cycle timing between primary and secondary scorers to prevent traffic bottlenecks near the alliance scoring zone.",
            "opponent_weaknesses": weaknesses,
            "threats": threats,
            "synergy": f"Combined alliance observed mobility: {round(sum(p['avg_distance_m'] for p in known_ours), 1)}m average total travel across scouted robots.",
            "expected_performance": {
                "our_cv_score_estimate": round(total_our_est, 1),
                "opp_cv_score_estimate": round(total_opp_est, 1),
                "uncertainty": f"±{max(15, round(35 / max(1, len(known_ours))))}% (based on {len(known_ours)}/3 scouted alliance robots)",
            },
            "field_overlays": overlays,
            "field_paths": paths,
        }

    @staticmethod
    def answer_question(
        question: str,
        our_alliance: str,
        our_teams: list[str],
        opp_teams: list[str],
        analytics: dict[str, Any],
    ) -> dict[str, Any]:
        q = question.lower().strip()
        strategy = StrategyAdvisor.build_match_strategy(our_alliance, our_teams, opp_teams, analytics)
        team_lookup = {t["team_number"]: t for t in analytics.get("teams", [])}
        our_known = [team_lookup[t] for t in our_teams if t in team_lookup]
        opp_known = [team_lookup[t] for t in opp_teams if t in team_lookup]

        if not strategy["has_sufficient_data"]:
            return {
                "category": "Insufficient Data",
                "answer": "There are currently no completed matches recorded in the database for these teams. Run and save a match in Live Matches first so the Strategy Agent can ground its answer in real scouting evidence.",
                "strategy": strategy,
            }

        if "auto" in q or "autonomous" in q:
            if not our_known:
                return {
                    "category": "Insufficient Data",
                    "answer": "None of our selected alliance teams have recorded autonomous telemetry yet.",
                    "strategy": strategy,
                }
            best = max(our_known, key=lambda x: (x["avg_auto_est"], x["avg_distance_m"]))
            return {
                "category": "CV Observation + Statistical Estimate",
                "answer": (
                    f"[CV Observation] Among our scouted robots, Team {best['team_number']} shows the strongest opening mobility "
                    f"({best['avg_distance_m']}m avg match travel, {best['avg_speed_mps']} m/s) with {best['avg_auto_est']} CV-estimated auto points "
                    f"across {best['matches_played']} match(es). Note: Official FMS auto scores have not been externally verified."
                ),
                "strategy": strategy,
            }

        if "weakness" in q or "opponent" in q or "threat" in q or "risk" in q:
            return {
                "category": "CV Observation & Strategic Recommendation",
                "answer": (
                    f"[CV Observations] Opponent Weaknesses: {' '.join(strategy['opponent_weaknesses'])} "
                    f"Key Threats: {' '.join(strategy['threats'])}"
                ),
                "strategy": strategy,
            }

        if "defen" in q:
            if not our_known:
                return {
                    "category": "Insufficient Data",
                    "answer": "No speed or foul discipline history exists yet to assign a dedicated defender.",
                    "strategy": strategy,
                }
            defender = min(
                our_known,
                key=lambda x: (x["avg_auto_est"] + x["avg_teleop_est"], -x["avg_speed_mps"]),
            )
            return {
                "category": "Strategic Recommendation",
                "answer": (
                    f"[Strategic Recommendation] Assign Team {defender['team_number']} to midfield defense. "
                    f"[CV Observation] They average {defender['avg_speed_mps']} m/s with {defender['avg_fouls']} fouls/match "
                    f"across {defender['matches_played']} recorded match(es), preserving higher-scoring teammates for uninterrupted cycles."
                ),
                "strategy": strategy,
            }

        if "together" in q or "synergy" in q:
            return {
                "category": "Statistical Estimate",
                "answer": (
                    f"[Statistical Estimate] {strategy['synergy']} "
                    f"Recommended role split: " + "; ".join(f"#{r['team_number']} -> {r['role']}" for r in strategy["roles"])
                ),
                "strategy": strategy,
            }

        roles_txt = "; ".join(f"Team {r['team_number']}: {r['role']}" for r in strategy["roles"])
        return {
            "category": "Strategic Recommendation (Evidence-Backed)",
            "answer": (
                f"[Strategic Recommendation] Recommended lineup roles: {roles_txt}. "
                f"[CV Observations] {strategy['teleop_strategy']} "
                f"[Statistical Estimate] Expected alliance output: {strategy['expected_performance'].get('our_cv_score_estimate', 0)} pts "
                f"({strategy['expected_performance'].get('uncertainty', 'N/A')})."
            ),
            "strategy": strategy,
        }