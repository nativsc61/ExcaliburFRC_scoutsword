import os
from typing import Any

import cv2
import numpy as np
import torch
import torchvision
from ultralytics import YOLO
from ultralytics.engine.results import Results


TOP_CROP_REL = 0.75

TARGET_CLASSES = {
    "BLUE_BUMPER": "blue",
    "RED_BUMPER": "red",
}


def _to_numpy(val: Any) -> np.ndarray:
    """ממיר בצורה בטוחה Tensor של PyTorch או מערך NumPy למערך NumPy."""
    if isinstance(val, torch.Tensor):
        return val.detach().cpu().numpy()
    return np.asarray(val)


class FastBumperReID:
    @staticmethod
    def extract_embedding(frame: np.ndarray, bbox: list[float]) -> np.ndarray | None:
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = map(int, bbox)
        x1 = max(0, min(w - 1, x1))
        y1 = max(0, min(h - 1, y1))
        x2 = max(x1 + 1, min(w, x2))
        y2 = max(y1 + 1, min(h, y2))

        crop = frame[y1:y2, x1:x2]
        if crop.size == 0 or crop.shape[0] < 4 or crop.shape[1] < 4:
            return None

        resized = cv2.resize(crop, (24, 12), interpolation=cv2.INTER_NEAREST)
        hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [8, 4], [0, 180, 0, 256]).flatten()
        aspect = np.array([(x2 - x1) / max(1.0, float(y2 - y1))], dtype=np.float32)
        feat = np.concatenate([hist, aspect]).astype(np.float32)

        norm = float(np.linalg.norm(feat))
        if norm > 1e-6:
            feat /= norm
        return feat

    @staticmethod
    def cosine_similarity(feat_a: np.ndarray | None, feat_b: np.ndarray | None) -> float:
        if feat_a is None or feat_b is None:
            return 0.0
        return float(np.clip(np.dot(feat_a, feat_b), 0.0, 1.0))


class AllianceRobotIDManager:
    POOLS = {
        "blue": [1, 2, 3],
        "red": [4, 5, 6],
    }

    def __init__(
        self,
        base_match_dist: float = 115.0,
        max_px_per_frame: float = 20.0,
        reid_weight: float = 0.2,
        init_frames_to_lock: int = 6,
    ):
        self.base_match_dist = base_match_dist
        self.max_px_per_frame = max_px_per_frame
        self.reid_weight = reid_weight
        self.init_frames_to_lock = init_frames_to_lock

        self.frame_idx: int = 0
        self.track_to_robot: dict[int, int] = {}
        self.robot_pos: dict[int, tuple[float, float]] = {}
        self.robot_velocity: dict[int, tuple[float, float]] = {}
        self.robot_last_frame: dict[int, int] = {}
        self.robot_gallery: dict[int, np.ndarray] = {}
        self.seen_frames: dict[int, int] = {rid: 0 for rid in range(1, 7)}
        self.identity_locked: dict[int, bool] = {rid: False for rid in range(1, 7)}
        self.slot_team_numbers: dict[int, str] = {}

    def configure_slots(self, blue_teams: list[str], red_teams: list[str]):
        self.slot_team_numbers = {}
        for idx, t in enumerate(blue_teams[:3], start=1):
            self.slot_team_numbers[idx] = str(t)
        for idx, t in enumerate(red_teams[:3], start=4):
            self.slot_team_numbers[idx] = str(t)

    def start_frame(self):
        self.frame_idx += 1

    def needs_reid(self, alliance: str) -> bool:
        return any(not self.identity_locked[rid] for rid in self.POOLS.get(alliance, []))

    def _register_original_appearance(self, rid: int, feat: np.ndarray | None):
        if feat is None or self.identity_locked[rid]:
            return
        self.seen_frames[rid] += 1
        if rid not in self.robot_gallery:
            self.robot_gallery[rid] = feat.copy()
        else:
            blended = 0.7 * self.robot_gallery[rid] + 0.3 * feat
            norm = float(np.linalg.norm(blended))
            if norm > 1e-6:
                self.robot_gallery[rid] = blended / norm

        if self.seen_frames[rid] >= self.init_frames_to_lock:
            self.identity_locked[rid] = True

    def _update_kinematics(self, rid: int, cx: float, cy: float):
        if rid in self.robot_pos:
            px, py = self.robot_pos[rid]
            dt_frames = max(1, self.frame_idx - self.robot_last_frame.get(rid, self.frame_idx - 1))
            inst_vx = (cx - px) / dt_frames
            inst_vy = (cy - py) / dt_frames
            old_vx, old_vy = self.robot_velocity.get(rid, (0.0, 0.0))
            self.robot_velocity[rid] = (
                0.6 * old_vx + 0.4 * inst_vx,
                0.6 * old_vy + 0.4 * inst_vy,
            )
        self.robot_pos[rid] = (cx, cy)
        self.robot_last_frame[rid] = self.frame_idx

    def _allowed_radius(self, rid: int) -> float:
        missed_frames = max(1, self.frame_idx - self.robot_last_frame.get(rid, self.frame_idx))
        return min(350.0, self.base_match_dist + missed_frames * self.max_px_per_frame)

    def assign(
        self,
        raw_id: int,
        alliance: str,
        cx: float,
        cy: float,
        feat: np.ndarray | None = None,
    ) -> int | None:
        if alliance not in self.POOLS:
            return None
        pool = self.POOLS[alliance]

        if raw_id in self.track_to_robot:
            rid = self.track_to_robot[raw_id]
            if rid in pool:
                if rid in self.robot_pos:
                    px, py = self.robot_pos[rid]
                    if float(np.hypot(cx - px, cy - py)) > self._allowed_radius(rid) * 1.4:
                        del self.track_to_robot[raw_id]
                    else:
                        self._update_kinematics(rid, cx, cy)
                        self._register_original_appearance(rid, feat)
                        return rid
                else:
                    self._update_kinematics(rid, cx, cy)
                    self._register_original_appearance(rid, feat)
                    return rid
            else:
                del self.track_to_robot[raw_id]

        active_rids = set(self.track_to_robot.values())
        free_rids = [rid for rid in pool if rid not in active_rids]
        if not free_rids:
            return None

        best_rid = None
        best_score = -1.0

        for rid in free_rids:
            if rid not in self.robot_pos:
                continue
            px, py = self.robot_pos[rid]
            missed = max(1, self.frame_idx - self.robot_last_frame.get(rid, self.frame_idx))
            vx, vy = self.robot_velocity.get(rid, (0.0, 0.0))
            pred_x = px + np.clip(vx * missed, -140.0, 140.0)
            pred_y = py + np.clip(vy * missed, -140.0, 140.0)

            dist = min(
                float(np.hypot(cx - pred_x, cy - pred_y)),
                float(np.hypot(cx - px, cy - py)),
            )
            max_r = self._allowed_radius(rid)
            if dist > max_r:
                continue

            spatial_score = max(0.0, 1.0 - (dist / max_r))
            gallery_feat = self.robot_gallery.get(rid)
            app_score = FastBumperReID.cosine_similarity(feat, gallery_feat)
            total_score = (
                (1.0 - self.reid_weight) * spatial_score + self.reid_weight * app_score
                if (feat is not None and gallery_feat is not None)
                else spatial_score
            )
            if total_score > best_score:
                best_score = total_score
                best_rid = rid

        if best_rid is None:
            uninitialized_rids = [rid for rid in free_rids if rid not in self.robot_pos]
            if uninitialized_rids:
                best_rid = uninitialized_rids[0]
            else:
                closest_rid = None
                closest_dist = 380.0
                for rid in free_rids:
                    px, py = self.robot_pos[rid]
                    d = float(np.hypot(cx - px, cy - py))
                    if d < closest_dist:
                        closest_dist = d
                        closest_rid = rid
                best_rid = closest_rid

        if best_rid is None:
            return None

        self.track_to_robot[raw_id] = best_rid
        self._update_kinematics(best_rid, cx, cy)
        self._register_original_appearance(best_rid, feat)
        return best_rid

    def sync_active_tracks(self, active_raw_ids: set[int]):
        stale = [tid for tid in self.track_to_robot if tid not in active_raw_ids]
        for tid in stale:
            del self.track_to_robot[tid]


class TopCamBumperTracker:
    def __init__(
        self,
        model_path: str = "best.pt",
        tracker_cfg: str = "bytetrack.yaml",
        conf: float = 0.25,
        imgsz: int = 416,
        top_crop_rel: float = TOP_CROP_REL,
        performance_mode: str = "auto",
    ):
        self.use_cuda = torch.cuda.is_available()
        self.device = 0 if self.use_cuda else "cpu"
        self.half = self.use_cuda
        if self.use_cuda:
            torch.backends.cudnn.benchmark = True

        self.performance_mode = performance_mode
        if performance_mode == "eco" or (performance_mode == "auto" and not self.use_cuda):
            self.imgsz = 320
            self.recommended_stride = 3
        elif performance_mode == "balanced":
            self.imgsz = 416
            self.recommended_stride = 2
        else:
            self.imgsz = 512 if self.use_cuda else 416
            self.recommended_stride = 1 if self.use_cuda else 2

        resolved_model = model_path
        if not self.use_cuda and os.path.exists("best.onnx"):
            resolved_model = "best.onnx"

        self.model_available = os.path.exists(resolved_model)
        self.model = YOLO(resolved_model) if self.model_available else None
        self.tracker_cfg = tracker_cfg
        self.conf = conf
        self.top_crop_rel = top_crop_rel

        self.allowed_cls_to_alliance: dict[int, str] = {}
        self.timer_cls_ids: set[int] = set()
        if self.model is not None:
            for cls_id, cls_name in self.model.names.items():
                norm = str(cls_name).strip().upper()
                if "TIMER" in norm or "CLOCK" in norm or "TIME" in norm:
                    self.timer_cls_ids.add(int(cls_id))
                elif norm in TARGET_CLASSES:
                    self.allowed_cls_to_alliance[int(cls_id)] = TARGET_CLASSES[norm]
                elif "BLUE" in norm:
                    self.allowed_cls_to_alliance[int(cls_id)] = "blue"
                elif "RED" in norm:
                    self.allowed_cls_to_alliance[int(cls_id)] = "red"

        self.allowed_cls_ids = list(self.allowed_cls_to_alliance.keys())
        self.all_detect_cls_ids = sorted(set(self.allowed_cls_ids) | self.timer_cls_ids)
        self.id_mgr = AllianceRobotIDManager()
        self.cached_timer_bbox: list[float] | None = None

    def crop_top_view(self, full_frame: np.ndarray) -> np.ndarray:
        h = full_frame.shape[0]
        split_y = max(1, min(h, int(h * self.top_crop_rel)))
        return full_frame[:split_y, :].copy()

    def detect_timer_crop(self, full_frame: np.ndarray) -> tuple[np.ndarray | None, list[float] | None]:
        """מאתר את אזור הטיימר מתוך הפריים המלא בעזרת מחלקת timer במודל best.pt"""
        if self.model is None or not self.timer_cls_ids:
            return None, None

        if self.cached_timer_bbox is None:
            results: Any = self.model.predict(
                full_frame,
                conf=0.15,
                imgsz=640,
                classes=list(self.timer_cls_ids),
                device=self.device,
                half=self.half,
                verbose=False,
            )
            res: Results | None = (
                results[0] if isinstance(results, list) and results else next(iter(results), None)
            )
            if res is not None and res.boxes is not None and len(res.boxes) > 0:
                confs_np = _to_numpy(res.boxes.conf)
                xyxy_np = _to_numpy(res.boxes.xyxy)
                best_idx = int(np.argmax(confs_np))
                self.cached_timer_bbox = [float(v) for v in xyxy_np[best_idx]]

        if self.cached_timer_bbox is None:
            return None, None

        fh, fw = full_frame.shape[:2]
        x1, y1, x2, y2 = map(int, self.cached_timer_bbox)
        pad_x = max(6, int((x2 - x1) * 0.08))
        pad_y = max(6, int((y2 - y1) * 0.12))
        x1 = max(0, min(fw - 1, x1 - pad_x))
        y1 = max(0, min(fh - 1, y1 - pad_y))
        x2 = max(x1 + 1, min(fw, x2 + pad_x))
        y2 = max(y1 + 1, min(fh, y2 + pad_y))
        crop = full_frame[y1:y2, x1:x2]
        return (crop.copy() if crop.size > 0 else None), self.cached_timer_bbox

    def process_frame(self, full_frame: np.ndarray) -> tuple[np.ndarray, dict[int, dict]]:
        self.id_mgr.start_frame()
        top_view = self.crop_top_view(full_frame)

        if self.model is None or not self.allowed_cls_ids:
            return top_view, {}

        results: Any = self.model.track(
            top_view,
            persist=True,
            tracker=self.tracker_cfg,
            conf=self.conf,
            iou=0.45,
            imgsz=self.imgsz,
            classes=self.allowed_cls_ids,
            device=self.device,
            half=self.half,
            verbose=False,
        )
        res: Results | None = (
            results[0] if isinstance(results, list) and results else next(iter(results), None)
        )

        top_dets: dict[int, dict] = {}
        active_ids: set[int] = set()

        boxes = res.boxes if res is not None else None
        if boxes is not None and len(boxes) > 0:
            xyxy = _to_numpy(boxes.xyxy)
            confs = _to_numpy(boxes.conf)
            clss = _to_numpy(boxes.cls).astype(int)
            ids = (
                _to_numpy(boxes.id).astype(int)
                if boxes.id is not None
                else np.arange(10000, 10000 + len(boxes), dtype=int)
            )

            items = list(zip(xyxy, ids, confs, clss))
            items.sort(
                key=lambda it: (0 if int(it[1]) in self.id_mgr.track_to_robot else 1, -float(it[2]))
            )

            for box, raw_id, c, cl in items:
                alliance = self.allowed_cls_to_alliance.get(int(cl))
                if alliance is None:
                    continue

                raw_id_int = int(raw_id)
                active_ids.add(raw_id_int)

                bbox = [float(v) for v in box]
                cx = (bbox[0] + bbox[2]) * 0.5
                cy = (bbox[1] + bbox[3]) * 0.5

                reid_feat = (
                    FastBumperReID.extract_embedding(top_view, bbox)
                    if self.id_mgr.needs_reid(alliance)
                    else None
                )
                rid = self.id_mgr.assign(raw_id_int, alliance, cx, cy, feat=reid_feat)
                if rid is not None:
                    conf_val = float(c)
                    team_num = self.id_mgr.slot_team_numbers.get(rid, f"Robot_{rid}")
                    if rid not in top_dets or conf_val > top_dets[rid]["conf"]:
                        top_dets[rid] = {
                            "bbox": bbox,
                            "conf": conf_val,
                            "cls_name": "BLUE_BUMPER" if alliance == "blue" else "RED_BUMPER",
                            "alliance": alliance,
                            "team_number": team_num,
                        }

        self.id_mgr.sync_active_tracks(active_ids)
        return top_view, top_dets

    @staticmethod
    def draw_view(
        view: np.ndarray,
        detections: dict[int, dict],
        fps: float | None = None,
    ) -> np.ndarray:
        vis = view.copy()
        for rid, info in detections.items():
            x1, y1, x2, y2 = map(int, info["bbox"])
            alliance = info["alliance"]
            team_num = info.get("team_number", f"ID {rid}")
            color = (255, 140, 0) if alliance == "blue" else (0, 0, 230)
            label = f"#{team_num} ({info['conf']:.2f})"

            cv2.rectangle(vis, (x1, y1), (x2, y2), color, 2)
            cv2.putText(
                vis,
                label,
                (x1, max(20, y1 - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                color,
                2,
            )

        if fps is not None:
            cv2.putText(
                vis,
                f"CV Engine: {fps:.1f} FPS",
                (12, 26),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (0, 255, 0),
                2,
            )
        return vis