# FRC Autonomous Scouting System (REBUILT 2026)

Full-stack local AI scouting platform combining real-time Computer Vision (`YOLOv8/YOLO11 + ByteTrack + Fast Re-ID`), 2D field homography, persistent SQLite match analytics, an evidence-backed AI Strategy Agent, and an Apple-inspired Liquid Glass interface.

## Quick Start

1. Place your trained bumper detection model **`best.pt`** (or **`best.onnx`** for fast CPU inference) and test video **`input.mp4`** in this folder.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Start the local server:
   ```bash
   python desktop_app.py
   ```

   creating a firebase_key.json file with the firebase key inside it is needed
   

