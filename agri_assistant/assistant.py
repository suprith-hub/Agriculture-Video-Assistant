"""Orchestrator: media -> diagnosis -> (PDF context + soil sensors) -> LLM answer."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple, Union

import numpy as np

from . import video
from .classifier import CropClassifier, Prediction
from .config import Settings, get_settings
from .rag import KnowledgeBase
from .sensors import SoilReading, fetch_latest

SYSTEM_PROMPT = (
    "You are an agronomy assistant helping a farmer. You are given a computer-vision "
    "diagnosis of their crop, optional soil sensor readings and excerpts from reference "
    "documents. Answer the question using the excerpts first and cite the source file "
    "name. If the excerpts do not cover it, say so and give clearly-labelled general "
    "advice. Be practical and concise, and never invent chemical doses: for pesticide or "
    "fertiliser quantities tell the farmer to confirm with a local agricultural "
    "extension officer or the product label."
)


@dataclass
class Diagnosis:
    label: str
    confidence: float
    ranking: List[Tuple[str, float]]
    frames_used: int
    uncertain: bool

    def markdown(self) -> str:
        lines = [f"**Detected:** {self.label} ({self.confidence:.0%} confidence, {self.frames_used} frame(s))"]
        if self.uncertain:
            lines.append("> Low confidence: retake the photo/video in good light, close to one affected leaf.")
        lines.append("")
        lines.append("Top matches: " + ", ".join(f"{n} {p:.0%}" for n, p in self.ranking))
        return "\n".join(lines)


class AgriAssistant:
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self._classifier: Optional[CropClassifier] = None
        self._kb = KnowledgeBase(self.settings)

    @property
    def classifier(self) -> CropClassifier:
        if self._classifier is None:
            self._classifier = CropClassifier(self.settings.model_path, self.settings.labels_path)
        return self._classifier

    # -- vision ----------------------------------------------------------
    def diagnose_frames(self, frames: Sequence[np.ndarray]) -> Diagnosis:
        pred: Prediction = self.classifier.predict(frames)
        return Diagnosis(pred.label, pred.confidence, pred.ranking, pred.frames_used, pred.confidence < self.settings.min_confidence)

    def diagnose(self, path: Union[str, Path]) -> Diagnosis:
        """Diagnose a video file or a single image."""
        s = self.settings
        if video.is_video(path):
            frames = video.extract_frames(path, s.frames_sampled, s.frames_kept)
        elif video.is_image(path):
            frames = [video.load_image(path)]
        else:
            raise ValueError(f"Unsupported file type: {path}")
        return self.diagnose_frames(frames)

    # -- sensors ---------------------------------------------------------
    def latest_soil(self) -> Optional[SoilReading]:
        return fetch_latest(self.settings)

    # -- language --------------------------------------------------------
    def ask(self, question: str, diagnosis: Optional[Diagnosis] = None, soil: Optional[SoilReading] = None) -> str:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI

        context_parts: List[str] = []
        if diagnosis is not None:
            context_parts.append(f"Vision diagnosis: {diagnosis.label} ({diagnosis.confidence:.0%} confidence).")
        if soil is not None:
            context_parts.append(soil.describe())
        chunks: List[str] = []
        if diagnosis is not None:
            chunks = self._kb.retrieve(diagnosis.label, f"{diagnosis.label}: {question}")
        excerpts = "\n\n".join(chunks) if chunks else "(no reference document matched this diagnosis)"
        user = "\n".join(context_parts) + f"\n\nReference excerpts:\n{excerpts}\n\nFarmer's question: {question}"
        llm = ChatOpenAI(model=self.settings.openai_model, temperature=0.2)
        return llm.invoke([SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=user)]).content
