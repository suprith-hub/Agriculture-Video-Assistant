"""Crop problem classifier: wraps a trained Keras model + its label list."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence, Tuple

import numpy as np


@dataclass
class Prediction:
    label: str
    confidence: float
    ranking: List[Tuple[str, float]]  # top classes, best first
    frames_used: int


def load_labels(path: Path) -> List[str]:
    labels = json.loads(Path(path).read_text())
    if not isinstance(labels, list) or not all(isinstance(x, str) for x in labels):
        raise ValueError(f"{path} must contain a JSON list of class names")
    return labels


class CropClassifier:
    def __init__(self, model_path: Path, labels_path: Path):
        model_path, labels_path = Path(model_path), Path(labels_path)
        if not model_path.exists():
            raise FileNotFoundError(
                f"Model not found: {model_path}\n"
                "Train one with `python train_classifier.py --data <dir>` or set MODEL_PATH."
            )
        if not labels_path.exists():
            raise FileNotFoundError(
                f"Labels file not found: {labels_path}\n"
                "It is written next to the model by train_classifier.py "
                "(a JSON list of class names, in training order)."
            )
        import tensorflow as tf  # imported lazily: heavy

        self.labels = load_labels(labels_path)
        self.model = tf.keras.models.load_model(model_path, compile=False)
        _, self.height, self.width, _ = self.model.input_shape
        # New models rescale inside the graph; legacy .h5 models expect /255 outside.
        self._needs_rescale = not any(isinstance(l, tf.keras.layers.Rescaling) for l in self.model.layers)
        n_out = self.model.output_shape[-1]
        if n_out != len(self.labels):
            raise ValueError(f"Model has {n_out} outputs but {labels_path.name} lists {len(self.labels)} classes")

    def _prepare(self, frames: Sequence[np.ndarray]) -> np.ndarray:
        import cv2

        batch = np.stack([cv2.resize(f, (self.width, self.height), interpolation=cv2.INTER_AREA) for f in frames])
        batch = batch.astype("float32")
        return batch / 255.0 if self._needs_rescale else batch

    def predict(self, frames: Sequence[np.ndarray], top: int = 3) -> Prediction:
        """Average class probabilities over all frames (more robust than a single frame)."""
        if len(frames) == 0:
            raise ValueError("No frames to classify")
        probs = self.model.predict(self._prepare(frames), verbose=0)
        mean = probs.mean(axis=0)
        total = float(mean.sum())
        if total > 0:
            mean = mean / total  # guard against sigmoid-trained legacy models
        order = np.argsort(mean)[::-1][:top]
        ranking = [(self.labels[i], float(mean[i])) for i in order]
        return Prediction(ranking[0][0], ranking[0][1], ranking, len(frames))
