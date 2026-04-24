from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from app.logger import get_logger
from app.models import DetectionResult
from app.models.violation_event import ViolationEvent


RULE_CONFIDENCE_INFERRED = 1.0
DEFAULT_CONFIRM_COUNTS = {
    "no_helmet": 2,
    "no_vest": 2,
    "smoking": 3,
}
SUPPORTED_VIOLATION_TYPES = ("smoking", "no_helmet", "no_vest")


@dataclass(slots=True)
class RuleState:
    confirm_hits: int = 0
    clear_misses: int = 0
    is_active: bool = False
    started_at: float | None = None
    last_seen_timestamp: float | None = None
    last_event_timestamp: float | None = None
    active_count: int = 0


@dataclass(slots=True)
class CandidateViolation:
    violation_type: str
    confidence: float
    count: int
    snapshot_bbox: list[int] | None


class RuleEngine:
    def __init__(
        self,
        confirm_counts: dict[str, int] | None = None,
        clear_count: int | None = None,
        session_end_grace_seconds: float | None = None,
        enable_reminder_events: bool | None = None,
        reminder_interval_seconds: float | None = None,
    ) -> None:
        self.logger = get_logger("video_monitor.rule_engine")
        confirm_counts = confirm_counts or dict(DEFAULT_CONFIRM_COUNTS)
        clear_count = 4 if clear_count is None else clear_count
        session_end_grace_seconds = (
            2.0 if session_end_grace_seconds is None else session_end_grace_seconds
        )
        enable_reminder_events = (
            False if enable_reminder_events is None else enable_reminder_events
        )
        reminder_interval_seconds = (
            60 if reminder_interval_seconds is None else reminder_interval_seconds
        )

        self.confirm_counts = {
            violation_type: max(
                1,
                int(confirm_counts.get(violation_type, DEFAULT_CONFIRM_COUNTS[violation_type])),
            )
            for violation_type in SUPPORTED_VIOLATION_TYPES
        }
        self.clear_count = max(1, int(clear_count))
        self.session_end_grace_seconds = max(0.0, float(session_end_grace_seconds))
        self.enable_reminder_events = bool(enable_reminder_events)
        self.reminder_interval_seconds = max(1.0, float(reminder_interval_seconds))
        self._states: dict[tuple[str, str], RuleState] = {}

    def process(self, detection_result: DetectionResult) -> list[ViolationEvent]:
        events: list[ViolationEvent] = []
        camera_id = detection_result.camera_id
        current_timestamp = self._normalize_timestamp(detection_result.timestamp)
        candidates = self._extract_candidate_violations(detection_result)
        candidate_map = {candidate.violation_type: candidate for candidate in candidates}

        for violation_type in SUPPORTED_VIOLATION_TYPES:
            state_key = (camera_id, violation_type)
            state = self._states.setdefault(state_key, RuleState())
            candidate = candidate_map.get(violation_type)
            event = None

            if candidate is not None:
                event = self._handle_hit(
                    camera_id=camera_id,
                    current_timestamp=current_timestamp,
                    candidate=candidate,
                    detection_result=detection_result,
                    state=state,
                )
            else:
                self._handle_miss(
                    current_timestamp=current_timestamp,
                    state=state,
                )

            if event is not None:
                events.append(event)

        return events

    def reset(self, camera_id: str | None = None) -> None:
        if camera_id is None:
            self._states.clear()
            return

        keys_to_remove = [
            state_key for state_key in self._states if state_key[0] == camera_id
        ]
        for state_key in keys_to_remove:
            self._states.pop(state_key, None)

    def _extract_candidate_violations(
        self,
        detection_result: DetectionResult,
    ) -> list[CandidateViolation]:
        detections = detection_result.detections
        candidates: list[CandidateViolation] = []

        smoking_detections = [
            detection for detection in detections if detection.class_name == "smoking"
        ]
        if smoking_detections:
            smoking_best = max(
                smoking_detections,
                key=lambda detection: detection.confidence,
            )
            candidates.append(
                CandidateViolation(
                    violation_type="smoking",
                    confidence=float(smoking_best.confidence),
                    count=len(smoking_detections),
                    snapshot_bbox=list(smoking_best.bbox),
                )
            )

        direct_no_helmet_detections = [
            detection for detection in detections if detection.class_name == "no_helmet"
        ]
        direct_no_vest_detections = [
            detection for detection in detections if detection.class_name == "no_vest"
        ]
        person_detections = [
            detection for detection in detections if detection.class_name == "person"
        ]
        has_helmet = any(
            detection.class_name == "helmet" for detection in detections
        )
        has_vest = any(detection.class_name == "vest" for detection in detections)

        if direct_no_helmet_detections:
            helmet_best = max(
                direct_no_helmet_detections,
                key=lambda detection: detection.confidence,
            )
            candidates.append(
                CandidateViolation(
                    violation_type="no_helmet",
                    confidence=float(helmet_best.confidence),
                    count=len(direct_no_helmet_detections),
                    snapshot_bbox=list(helmet_best.bbox),
                )
            )
        elif person_detections and not has_helmet:
            candidates.append(
                CandidateViolation(
                    violation_type="no_helmet",
                    confidence=RULE_CONFIDENCE_INFERRED,
                    count=len(person_detections),
                    snapshot_bbox=list(person_detections[0].bbox),
                )
            )

        if direct_no_vest_detections:
            vest_best = max(
                direct_no_vest_detections,
                key=lambda detection: detection.confidence,
            )
            candidates.append(
                CandidateViolation(
                    violation_type="no_vest",
                    confidence=float(vest_best.confidence),
                    count=len(direct_no_vest_detections),
                    snapshot_bbox=list(vest_best.bbox),
                )
            )
        elif person_detections and not has_vest:
            candidates.append(
                CandidateViolation(
                    violation_type="no_vest",
                    confidence=RULE_CONFIDENCE_INFERRED,
                    count=len(person_detections),
                    snapshot_bbox=list(person_detections[0].bbox),
                )
            )

        return candidates

    def _handle_hit(
        self,
        camera_id: str,
        current_timestamp: float,
        candidate: CandidateViolation,
        detection_result: DetectionResult,
        state: RuleState,
    ) -> ViolationEvent | None:
        state.last_seen_timestamp = current_timestamp
        state.clear_misses = 0

        if not state.is_active:
            state.confirm_hits += 1
            if state.confirm_hits < self.confirm_counts[candidate.violation_type]:
                return None

            state.is_active = True
            state.started_at = current_timestamp
            state.last_event_timestamp = current_timestamp
            state.active_count = candidate.count
            return self._build_event(
                camera_id=camera_id,
                candidate=candidate,
                current_timestamp=current_timestamp,
                detection_result=detection_result,
                state=state,
                event_kind="start",
            )

        if candidate.count != state.active_count:
            state.active_count = candidate.count
            state.last_event_timestamp = current_timestamp
            return self._build_event(
                camera_id=camera_id,
                candidate=candidate,
                current_timestamp=current_timestamp,
                detection_result=detection_result,
                state=state,
                event_kind="update",
            )

        state.confirm_hits = self.confirm_counts[candidate.violation_type]
        if not self.enable_reminder_events:
            return None

        if state.last_event_timestamp is not None:
            if (current_timestamp - state.last_event_timestamp) < self.reminder_interval_seconds:
                return None

        state.last_event_timestamp = current_timestamp
        return self._build_event(
            camera_id=camera_id,
            candidate=candidate,
            current_timestamp=current_timestamp,
            detection_result=detection_result,
            state=state,
            event_kind="reminder",
        )

    def _handle_miss(
        self,
        current_timestamp: float,
        state: RuleState,
    ) -> None:
        if not state.is_active:
            state.confirm_hits = 0
            state.clear_misses = 0
            state.last_seen_timestamp = None
            return

        if state.last_seen_timestamp is not None:
            if (current_timestamp - state.last_seen_timestamp) < self.session_end_grace_seconds:
                return

        state.clear_misses += 1
        if state.clear_misses < self.clear_count:
            return

        self._reset_state(state)

    def _build_event(
        self,
        camera_id: str,
        candidate: CandidateViolation,
        current_timestamp: float,
        detection_result: DetectionResult,
        state: RuleState,
        event_kind: str,
    ) -> ViolationEvent:
        duration_seconds = 0.0
        if state.started_at is not None:
            duration_seconds = max(0.0, current_timestamp - state.started_at)

        return ViolationEvent(
            event_id=str(uuid4()),
            camera_id=camera_id,
            violation_type=candidate.violation_type,
            timestamp=self._timestamp_to_iso(current_timestamp),
            confidence=float(candidate.confidence),
            snapshot_bbox=candidate.snapshot_bbox,
            meta={
                "event_kind": event_kind,
                "session_started_at": self._timestamp_to_iso(state.started_at or current_timestamp),
                "duration_seconds": round(duration_seconds, 3),
                "is_active": state.is_active,
                "violation_count": int(candidate.count),
                "confirm_required": self.confirm_counts[candidate.violation_type],
                "clear_count": self.clear_count,
                "session_end_grace_seconds": self.session_end_grace_seconds,
                "frame_width": detection_result.frame_width,
                "frame_height": detection_result.frame_height,
            },
        )

    def _reset_state(self, state: RuleState) -> None:
        state.confirm_hits = 0
        state.clear_misses = 0
        state.is_active = False
        state.started_at = None
        state.last_seen_timestamp = None
        state.last_event_timestamp = None
        state.active_count = 0

    def _normalize_timestamp(self, timestamp: object) -> float:
        if isinstance(timestamp, (int, float)):
            return float(timestamp)

        if isinstance(timestamp, datetime):
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            return timestamp.timestamp()

        if isinstance(timestamp, str) and timestamp:
            try:
                normalized = timestamp.replace("Z", "+00:00")
                parsed = datetime.fromisoformat(normalized)
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                return parsed.timestamp()
            except ValueError:
                self.logger.warning("Failed to parse timestamp %s, using current time.", timestamp)

        return datetime.now(timezone.utc).timestamp()

    def _timestamp_to_iso(self, timestamp: float) -> str:
        return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()
