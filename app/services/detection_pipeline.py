from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.logger import get_logger
from app.models import DetectionItem, DetectionResult
from app.services.model_manager import ModelManager
from app.utils import (
    get_display_label,
    normalize_label_name,
    should_display_violation_overlay,
)

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover - optional dependency fallback
    Image = None
    ImageDraw = None
    ImageFont = None


CLASS_COLOR_MAP = {
    "person": (59, 130, 246),
    "helmet": (34, 197, 94),
    "vest": (245, 158, 11),
    "smoking": (239, 68, 68),
    "no_vest": (245, 158, 11),
    "no_helmet": (239, 68, 68),
}

FONT_CANDIDATES = (
    Path("C:/Windows/Fonts/msyh.ttc"),
    Path("C:/Windows/Fonts/msyhbd.ttc"),
    Path("C:/Windows/Fonts/simhei.ttf"),
)


class DetectionPipeline:
    def __init__(self, model_manager: ModelManager | None = None) -> None:
        self.logger = get_logger("video_monitor.detection_pipeline")
        self.model_manager = model_manager or ModelManager()

    def detect(self, camera_id: str, frame: np.ndarray) -> DetectionResult:
        if frame is None or not hasattr(frame, "shape") or len(frame.shape) < 2:
            self.logger.warning("Received invalid frame for camera %s.", camera_id)
            return DetectionResult.empty(camera_id, 0, 0)
        if not hasattr(frame, "size") or frame.size == 0:
            self.logger.warning("Received empty frame for camera %s.", camera_id)
            return DetectionResult.empty(camera_id, 0, 0)

        frame_height, frame_width = frame.shape[:2]
        empty_result = DetectionResult.empty(camera_id, frame_width, frame_height)

        try:
            model_outputs = self.model_manager.predict_all(frame)
            if not model_outputs:
                return empty_result
            detections = self._merge_detections(model_outputs)
            return DetectionResult(
                camera_id=camera_id,
                timestamp=datetime.now(timezone.utc).isoformat(),
                frame_width=frame_width,
                frame_height=frame_height,
                detections=detections,
            )
        except Exception as exc:
            self.logger.exception("Detection failed for camera %s: %s", camera_id, exc)
            return empty_result

    def annotate_frame(
        self,
        frame: np.ndarray,
        detection_result: DetectionResult,
    ) -> np.ndarray:
        if frame is None or not hasattr(frame, "shape") or frame.size == 0:
            self.logger.warning("Cannot annotate invalid frame.")
            return frame

        if not detection_result.detections:
            return frame.copy()

        annotated_frame = frame.copy()
        text_specs: list[tuple[int, int, str, tuple[int, int, int]]] = []

        try:
            for detection in detection_result.detections:
                if not should_display_violation_overlay(detection.class_name):
                    continue
                x1, y1, x2, y2 = detection.bbox
                color = CLASS_COLOR_MAP.get(detection.class_name, (148, 163, 184))
                label = f"{get_display_label(detection.class_name)} {detection.confidence:.2f}"

                cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)
                text_specs.append((x1, y1, label, color))

            if not text_specs:
                return frame.copy()
            annotated_frame = self._draw_detection_labels(annotated_frame, text_specs)
        except Exception as exc:
            self.logger.exception("Failed to annotate frame: %s", exc)

        return annotated_frame

    def _merge_detections(
        self,
        model_outputs: dict[str, list[dict[str, Any]]],
    ) -> list[DetectionItem]:
        merged: list[DetectionItem] = []
        for model_name, detections in model_outputs.items():
            for detection in detections:
                try:
                    unified_class_name = self._normalize_class_name(
                        detection["raw_class_name"]
                    )
                    merged.append(
                        DetectionItem(
                            class_name=unified_class_name,
                            confidence=round(float(detection["confidence"]), 4),
                            bbox=self._clip_bbox(detection["bbox"]),
                            source_model=model_name,
                        )
                    )
                except (KeyError, TypeError, ValueError) as exc:
                    self.logger.warning(
                        "Skipping malformed detection from model %s: %s",
                        model_name,
                        exc,
                    )
        return merged

    def _normalize_class_name(self, raw_class_name: str) -> str:
        return normalize_label_name(raw_class_name)

    def _clip_bbox(self, bbox: list[int]) -> list[int]:
        if len(bbox) != 4:
            return [0, 0, 0, 0]

        x1, y1, x2, y2 = bbox
        return [
            max(0, int(x1)),
            max(0, int(y1)),
            max(0, int(x2)),
            max(0, int(y2)),
        ]

    def _draw_detection_labels(
        self,
        frame: np.ndarray,
        text_specs: list[tuple[int, int, str, tuple[int, int, int]]],
    ) -> np.ndarray:
        if not text_specs:
            return frame

        if Image is None or ImageDraw is None or ImageFont is None:
            return self._draw_labels_with_opencv(frame, text_specs)

        font = _load_chinese_font(20)
        if font is None:
            return self._draw_labels_with_opencv(frame, text_specs)

        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(rgb_frame)
        drawer = ImageDraw.Draw(image)

        for x1, y1, label, color in text_specs:
            left = max(0, x1)
            top = max(0, y1 - 30)
            text_box = drawer.textbbox((left, top), label, font=font)
            padding_x = 8
            padding_y = 4
            bg_left = max(0, text_box[0] - padding_x)
            bg_top = max(0, text_box[1] - padding_y)
            bg_right = min(image.width, text_box[2] + padding_x)
            bg_bottom = min(image.height, text_box[3] + padding_y)
            drawer.rectangle(
                (bg_left, bg_top, bg_right, bg_bottom),
                fill=(color[2], color[1], color[0]),
            )
            drawer.text(
                (bg_left + padding_x // 2, bg_top + padding_y // 2),
                label,
                font=font,
                fill=(255, 255, 255),
            )

        return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)

    def _draw_labels_with_opencv(
        self,
        frame: np.ndarray,
        text_specs: list[tuple[int, int, str, tuple[int, int, int]]],
    ) -> np.ndarray:
        for x1, y1, label, color in text_specs:
            cv2.putText(
                frame,
                label,
                (x1, max(y1 - 10, 20)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                color,
                2,
                cv2.LINE_AA,
            )
        return frame


@lru_cache(maxsize=4)
def _load_chinese_font(font_size: int):
    if ImageFont is None:
        return None

    for candidate in FONT_CANDIDATES:
        if not candidate.exists():
            continue
        try:
            return ImageFont.truetype(str(candidate), font_size)
        except OSError:
            continue
    return None
