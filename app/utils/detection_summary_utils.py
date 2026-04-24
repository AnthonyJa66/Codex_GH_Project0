from __future__ import annotations

from app.models import DetectionResult
from app.utils.label_utils import normalize_label_name


VIOLATION_COUNT_KEYS = ("no_helmet_count", "no_vest_count", "smoking_count")


def summarize_violation_counts(detection_result: DetectionResult) -> dict[str, int]:
    detections = detection_result.detections
    normalized_names = [normalize_label_name(item.class_name) for item in detections]

    direct_no_helmet = sum(1 for name in normalized_names if name == "no_helmet")
    direct_no_vest = sum(1 for name in normalized_names if name == "no_vest")
    smoking_count = sum(1 for name in normalized_names if name == "smoking")

    if direct_no_helmet == 0:
        person_count = sum(1 for name in normalized_names if name == "person")
        has_helmet = any(name == "helmet" for name in normalized_names)
        if person_count > 0 and not has_helmet:
            direct_no_helmet = person_count

    if direct_no_vest == 0:
        person_count = sum(1 for name in normalized_names if name == "person")
        has_vest = any(name == "vest" for name in normalized_names)
        if person_count > 0 and not has_vest:
            direct_no_vest = person_count

    return {
        "no_helmet_count": direct_no_helmet,
        "no_vest_count": direct_no_vest,
        "smoking_count": smoking_count,
    }
