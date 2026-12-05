"""Frame extraction from videos / camera streams (OpenCV)."""

from __future__ import annotations

from pathlib import Path
from typing import List, Union

import numpy as np

VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v", ".mpg", ".mpeg"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


def is_video(path: Union[str, Path]) -> bool:
    return Path(path).suffix.lower() in VIDEO_EXTS


def is_image(path: Union[str, Path]) -> bool:
    return Path(path).suffix.lower() in IMAGE_EXTS


def sharpness(frame: np.ndarray) -> float:
    """Variance of the Laplacian: higher means a sharper (less blurry) frame."""
    import cv2

    gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def select_sharpest(frames: List[np.ndarray], keep: int) -> List[np.ndarray]:
    """Keep the `keep` sharpest frames, preserving their original order."""
    if keep <= 0 or len(frames) <= keep:
        return frames
    scores = [sharpness(f) for f in frames]
    best = sorted(np.argsort(scores)[-keep:])
    return [frames[i] for i in best]


def load_image(path: Union[str, Path]) -> np.ndarray:
    """Read an image file as an RGB uint8 array."""
    import cv2

    bgr = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError(f"Could not read image: {path}")
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


def extract_frames(path: Union[str, Path], sample: int = 16, keep: int = 5) -> List[np.ndarray]:
    """Sample `sample` evenly spaced frames from a video and return the `keep`
    sharpest ones as RGB arrays. Falls back to sequential reading when the
    container does not report a frame count (e.g. some streams)."""
    import cv2

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError(f"Could not open video: {path}")
    try:
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        frames: List[np.ndarray] = []
        if total > 0:
            for idx in np.linspace(0, total - 1, num=min(sample, total), dtype=int):
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
                ok, bgr = cap.read()
                if ok:
                    frames.append(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        else:
            step, i = 15, 0
            while len(frames) < sample:
                ok, bgr = cap.read()
                if not ok:
                    break
                if i % step == 0:
                    frames.append(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                i += 1
    finally:
        cap.release()
    if not frames:
        raise ValueError(f"No readable frames in video: {path}")
    return select_sharpest(frames, keep)


def grab_camera_frames(source: Union[int, str] = 0, sample: int = 16, keep: int = 5, interval: int = 5) -> List[np.ndarray]:
    """Grab frames from a live camera (`0` = default webcam, or an RTSP/HTTP URL),
    taking every `interval`-th frame, and return the sharpest ones."""
    import cv2

    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise ValueError(f"Could not open camera source: {source}")
    frames: List[np.ndarray] = []
    try:
        i = 0
        while len(frames) < sample:
            ok, bgr = cap.read()
            if not ok:
                break
            if i % interval == 0:
                frames.append(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
            i += 1
    finally:
        cap.release()
    if not frames:
        raise ValueError(f"Camera produced no frames: {source}")
    return select_sharpest(frames, keep)
