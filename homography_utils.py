import json
import os
import cv2
import numpy as np


def compute_homography(
    image_points: list[list[float]],
    real_world_points: list[list[float]],
    out_json: str = "homography_config.json",
) -> np.ndarray:
    pts_src = np.array(image_points, dtype=np.float32)
    pts_dst = np.array(real_world_points, dtype=np.float32)
    h_matrix, _ = cv2.findHomography(pts_src, pts_dst)
    if h_matrix is None:
        raise ValueError("Failed to compute homography matrix from given points.")

    config_data = {
        "homography_matrix": h_matrix.tolist(),
        "image_points": image_points,
        "real_world_points": real_world_points,
    }
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(config_data, f, indent=4)

    return h_matrix


def load_homography(json_path: str = "homography_config.json") -> np.ndarray | None:
    if not os.path.exists(json_path):
        return None
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return np.array(data["homography_matrix"], dtype=np.float32)


def pixel_to_field_2d(
    px: float,
    py: float,
    h_matrix: np.ndarray,
    field_length: float = 16.5,
    field_width: float = 8.2,
) -> tuple[float, float]:
    pt = np.array([[[float(px), float(py)]]], dtype=np.float32)
    transformed = cv2.perspectiveTransform(pt, h_matrix)[0][0]
    fx = float(np.clip(transformed[0], 0.0, field_length))
    fy = float(np.clip(transformed[1], 0.0, field_width))
    return (round(fx, 3), round(fy, 3))
