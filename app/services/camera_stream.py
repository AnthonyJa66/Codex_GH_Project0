from __future__ import annotations

import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any

import cv2

from app.logger import get_logger
from app.models.video_source import (
    SOURCE_TYPE_NVR_RTSP,
    SOURCE_TYPE_RTSP_CAMERA,
    SUPPORTED_SOURCE_TYPES,
)


STREAM_STATUS_STOPPED = "stopped"
STREAM_STATUS_CONNECTING = "connecting"
STREAM_STATUS_RUNNING = "running"
STREAM_STATUS_RECONNECTING = "reconnecting"
STREAM_STATUS_ERROR = "error"


@dataclass(slots=True)
class CameraConfig:
    id: str
    name: str
    source_type: str
    rtsp_url: str
    enabled: bool
    fps_target: int
    retry_interval_seconds: int
    max_reconnect_attempts: int
    resolution_width: int
    resolution_height: int
    location: str = ""
    nvr_name: str = ""
    nvr_host: str = ""
    nvr_port: int = 554
    channel_no: str = ""
    username: str = ""
    password: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CameraConfig":
        resolution = data.get("resolution", {})
        known_keys = {
            "id",
            "camera_id",
            "name",
            "source_type",
            "rtsp_url",
            "enabled",
            "fps_target",
            "retry_interval_seconds",
            "max_reconnect_attempts",
            "resolution",
            "location",
            "nvr_name",
            "nvr_host",
            "nvr_port",
            "channel_no",
            "username",
            "password",
        }
        extra = {key: value for key, value in data.items() if key not in known_keys}
        camera_id = str(data.get("camera_id") or data["id"])
        return cls(
            id=camera_id,
            name=str(data["name"]),
            source_type=str(data.get("source_type") or SOURCE_TYPE_RTSP_CAMERA),
            rtsp_url=str(data.get("rtsp_url", "")),
            enabled=bool(data["enabled"]),
            fps_target=int(data["fps_target"]),
            retry_interval_seconds=int(data["retry_interval_seconds"]),
            max_reconnect_attempts=int(data["max_reconnect_attempts"]),
            resolution_width=int(resolution["width"]),
            resolution_height=int(resolution["height"]),
            location=str(data.get("location", "")),
            nvr_name=str(data.get("nvr_name", "")),
            nvr_host=str(data.get("nvr_host", "")),
            nvr_port=int(data.get("nvr_port", 554) or 554),
            channel_no=str(data.get("channel_no", "")),
            username=str(data.get("username", "")),
            password=str(data.get("password", "")),
            extra=extra,
        )

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["camera_id"] = payload["id"]
        payload["resolution"] = {
            "width": payload.pop("resolution_width"),
            "height": payload.pop("resolution_height"),
        }
        return payload

    def resolve_stream_url(self) -> str:
        return self.rtsp_url.strip()


class CameraStream:
    def __init__(self, config: CameraConfig):
        self.config = config
        self.logger = get_logger(f"video_monitor.camera.{self.config.id}")
        self._frame_lock = threading.Lock()
        self._status_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._capture: cv2.VideoCapture | None = None
        self._latest_frame = None
        self._status = STREAM_STATUS_STOPPED
        self._last_error = ""
        self._reconnect_attempts = 0
        self._frames_read = 0
        self._last_fps = 0.0
        self._fps_window_started_at = time.monotonic()
        self._last_frame_at = None
        self._latest_frame_id = 0

    def start(self) -> None:
        with self._status_lock:
            if self._thread and self._thread.is_alive():
                self.logger.warning("Camera stream is already running.")
                return

            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name=f"CameraStream-{self.config.id}",
                daemon=True,
            )
            self._thread.start()
            self.logger.info("Camera stream thread started.")

    def stop(self, join_timeout: float = 5.0) -> None:
        self.logger.info("Stopping camera stream.")
        self._stop_event.set()
        self._release_capture()

        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=join_timeout)
            if thread.is_alive():
                self.logger.warning("Camera stream thread did not exit within timeout.")

        self._release_capture()
        with self._frame_lock:
            self._latest_frame = None
        self._set_status(STREAM_STATUS_STOPPED, "")
        self.logger.info("Camera stream stopped.")

    def get_frame(self, copy: bool = True):
        with self._frame_lock:
            if self._latest_frame is None:
                return None
            if copy:
                return self._latest_frame.copy()
            return self._latest_frame

    def get_frame_packet(self, copy: bool = True) -> dict[str, Any] | None:
        with self._frame_lock:
            if self._latest_frame is None:
                return None

            frame = self._latest_frame.copy() if copy else self._latest_frame
            return {
                "frame": frame,
                "frame_id": self._latest_frame_id,
                "captured_at": self._last_frame_at,
            }

    def get_status(self) -> dict[str, Any]:
        with self._status_lock:
            return {
                "camera_id": self.config.id,
                "camera_name": self.config.name,
                "enabled": self.config.enabled,
                "source_type": self.config.source_type,
                "status": self._status,
                "fps": round(self._last_fps, 2),
                "last_error": self._last_error,
                "reconnect_attempts": self._reconnect_attempts,
                "last_frame_at": self._last_frame_at,
                "thread_alive": bool(self._thread and self._thread.is_alive()),
            }

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                if not self._connect():
                    if not self._handle_reconnect_wait("initial connection failed"):
                        break
                    continue

                self._reconnect_attempts = 0
                self._set_status(STREAM_STATUS_RUNNING, "")
                self.logger.info("Camera stream is running.")

                while not self._stop_event.is_set():
                    if not self._read_frame():
                        break

                if self._stop_event.is_set():
                    break

                self._release_capture()
                if not self._handle_reconnect_wait("frame read failed"):
                    break
            except Exception as exc:
                self.logger.exception("Unexpected camera stream error: %s", exc)
                self._set_status(STREAM_STATUS_ERROR, str(exc))
                self._release_capture()
                if not self._handle_reconnect_wait(str(exc)):
                    break

        self._release_capture()
        if self._stop_event.is_set():
            self._set_status(STREAM_STATUS_STOPPED, "")

    def _connect(self) -> bool:
        stream_url = self.config.resolve_stream_url()
        self._set_status(STREAM_STATUS_CONNECTING, "")
        self.logger.info(
            "Connecting to stream. camera_id=%s source_type=%s url=%s",
            self.config.id,
            self.config.source_type,
            stream_url,
        )

        if not stream_url:
            self._set_status(STREAM_STATUS_ERROR, "Stream URL is empty.")
            self.logger.error(
                "Stream URL is empty. camera_id=%s source_type=%s",
                self.config.id,
                self.config.source_type,
            )
            return False

        self._release_capture()
        capture = self._open_capture(stream_url)

        if not capture or not capture.isOpened():
            self._set_status(STREAM_STATUS_ERROR, "Unable to open stream.")
            self.logger.error("Failed to open stream.")
            if capture:
                capture.release()
            return False

        capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.config.resolution_width)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config.resolution_height)
        if hasattr(cv2, "CAP_PROP_BUFFERSIZE"):
            try:
                capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            except Exception:
                self.logger.debug("Capture backend does not support CAP_PROP_BUFFERSIZE.")
        self._capture = capture
        self.logger.info(
            "Connected to stream with target resolution %sx%s.",
            self.config.resolution_width,
            self.config.resolution_height,
        )
        return True

    def _read_frame(self) -> bool:
        if self._capture is None:
            self._set_status(STREAM_STATUS_ERROR, "Capture is not initialized.")
            return False

        success, frame = self._capture.read()
        if not success or frame is None:
            self._set_status(STREAM_STATUS_ERROR, "Failed to read frame from stream.")
            self.logger.warning("Failed to read frame from stream.")
            return False

        if not hasattr(frame, "size") or frame.size == 0:
            self._set_status(STREAM_STATUS_ERROR, "Received empty frame from stream.")
            self.logger.warning("Received empty frame from stream.")
            return False

        with self._frame_lock:
            self._latest_frame = frame
            self._latest_frame_id += 1

        self._frames_read += 1
        self._last_frame_at = time.strftime("%Y-%m-%d %H:%M:%S")
        self._update_fps()
        return True

    def _open_capture(self, stream_url: str) -> cv2.VideoCapture:
        preferred_backend = getattr(cv2, "CAP_FFMPEG", None)
        if preferred_backend is not None:
            capture = cv2.VideoCapture(stream_url, preferred_backend)
            if capture and capture.isOpened():
                return capture
            if capture:
                capture.release()

        return cv2.VideoCapture(stream_url)

    def _update_fps(self) -> None:
        now = time.monotonic()
        elapsed = now - self._fps_window_started_at
        if elapsed >= 1.0:
            self._last_fps = self._frames_read / elapsed
            self._frames_read = 0
            self._fps_window_started_at = now

    def _handle_reconnect_wait(self, reason: str) -> bool:
        self._reconnect_attempts += 1
        max_attempts = self.config.max_reconnect_attempts

        if max_attempts > 0 and self._reconnect_attempts > max_attempts:
            self._set_status(
                STREAM_STATUS_ERROR,
                f"Reconnect attempts exceeded limit: {reason}",
            )
            self.logger.error(
                "Reconnect attempts exceeded max limit (%s).", max_attempts
            )
            return False

        self._set_status(STREAM_STATUS_RECONNECTING, reason)
        self.logger.warning(
            "Camera stream reconnecting in %s seconds. Attempt %s. Reason: %s",
            self.config.retry_interval_seconds,
            self._reconnect_attempts,
            reason,
        )
        self._stop_event.wait(self.config.retry_interval_seconds)
        return not self._stop_event.is_set()

    def _set_status(self, status: str, error_message: str) -> None:
        with self._status_lock:
            self._status = status
            self._last_error = error_message

    def _release_capture(self) -> None:
        capture = self._capture
        self._capture = None
        if capture is not None:
            try:
                capture.release()
            except Exception as exc:
                self.logger.exception("Failed to release capture: %s", exc)
