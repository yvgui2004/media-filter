"""Local video content tagging: ffmpeg frame extraction + YOLOv8 ONNX inference.

Pure Python/NumPy, no Qt — testable without opening the window. The ONNX
runtime import is lazy so the app still starts (and scans) when the AI extra
is not installed.
"""

# numpy is imported defensively below; type checkers treat the fallback as None.
# The AI extras are optional, so missing numpy/cv2/onnxruntime must not fail the
# type check for a scan-only install.
# pyright: reportOptionalMemberAccess=false, reportInvalidTypeForm=false, reportMissingImports=false

from __future__ import annotations

import hashlib
import math
import logging
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import color_tags, gpu

try:  # optional: the app must still start for users who never use AI tagging
    import numpy as np
except ImportError:  # pragma: no cover - exercised only on minimal installs
    np = None

from .vocabulary import TAG_FALLBACK_NAMES

logger = logging.getLogger(__name__)

INPUT_SIZE = 640
PAD_COLOR = 0x727272          # letterbox fill, matches Ultralytics' 114 grey
RAW_FRAME_BYTES = INPUT_SIZE * INPUT_SIZE * 3

# COCO-80 class names, in YOLO output order.
COCO_NAMES = [
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat",
    "traffic light", "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat",
    "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe", "backpack",
    "umbrella", "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball",
    "kite", "baseball bat", "baseball glove", "skateboard", "surfboard", "tennis racket",
    "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
    "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair",
    "couch", "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse",
    "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
    "refrigerator", "book", "clock", "vase", "scissors", "teddy bear", "hair drier",
    "toothbrush",
]

# COCO class -> built-in tag id. Only classes the local model can actually
# recognise are mapped; scene / shot-size / technical tags are cloud-only.
COCO_TO_TAG_ID = {
    "person": "person",
    "tv": "screen",
    "laptop": "computer",
    "cell phone": "phone",
    "cat": "cat",
    "dog": "dog",
    "car": "car",
    "bus": "car",
    "truck": "car",
    "bicycle": "car",
    "motorcycle": "car",
    "pizza": "food",
    "banana": "food",
    "sandwich": "food",
    "orange": "food",
    "broccoli": "food",
    "carrot": "food",
    "hot dog": "food",
    "donut": "food",
    "cake": "food",
    "bowl": "food",
}

LOCAL_TAG_IDS = frozenset(COCO_TO_TAG_ID.values())

def tally_detections(
    detections: list[Detection],
    enabled_tags: set[str] | None = None,
) -> dict[str, int]:
    """Count COCO detections as the app's built-in tag labels.

    The local model can only see a subset of the built-in vocabulary; scene,
    shot-size and technical tags need the cloud model. ``enabled_tags`` is the
    list of tag ids the user kept in Settings -- detections outside it are
    dropped so local results obey the same palette as cloud results.
    """
    allowed = LOCAL_TAG_IDS if enabled_tags is None else set(enabled_tags)
    votes: dict[str, int] = {}
    for det in detections:
        tag_id = COCO_TO_TAG_ID.get(det.name)
        if tag_id is None or tag_id not in allowed:
            continue
        label = TAG_FALLBACK_NAMES.get(tag_id, tag_id)
        votes[label] = votes.get(label, 0) + 1
    return votes


@dataclass
class FrameTally:
    """One frame's base-tag counts plus colour votes per base label."""

    votes: dict[str, int] = field(default_factory=dict)
    color_votes: dict[str, dict[str, int]] = field(default_factory=dict)
    class_frames: dict[str, int] = field(default_factory=dict)


def tally_frame(
    detections: list[Detection],
    frame_rgb: np.ndarray | None = None,
    enabled_tags: set[str] | None = None,
    color_tags_enabled: bool = True,
) -> FrameTally:
    """Count base tags and one colour vote per class for this frame.

    A frame may contain several cats; only the largest box votes on colour so
    a tiny background cat cannot outvote the subject. Colour sampling is
    skipped entirely when ``frame_rgb`` is absent (unit tests, decode failure)
    or the feature is disabled.
    """
    allowed = LOCAL_TAG_IDS if enabled_tags is None else set(enabled_tags)
    tally = FrameTally()
    best_by_label: dict[str, tuple[float, Detection]] = {}

    for det in detections:
        tag_id = COCO_TO_TAG_ID.get(det.name)
        if tag_id is None or tag_id not in allowed:
            continue
        label = TAG_FALLBACK_NAMES.get(tag_id, tag_id)
        tally.votes[label] = tally.votes.get(label, 0) + 1
        if (
            not color_tags_enabled
            or frame_rgb is None
            or tag_id not in color_tags.COLOR_BASE_IDS
            or det.name not in color_tags.COLOR_COCO_CLASSES
        ):
            continue
        area = max(0.0, float(det.box[2])) * max(0.0, float(det.box[3]))
        current = best_by_label.get(label)
        if current is None or area > current[0]:
            best_by_label[label] = (area, det)

    for label, entry in best_by_label.items():
        det = entry[1]
        tally.class_frames[label] = tally.class_frames.get(label, 0) + 1
        tag_id = COCO_TO_TAG_ID.get(det.name)
        kind = "vehicle" if tag_id == "car" else "animal"
        guess = color_tags.classify_box(frame_rgb, det.box, kind)
        if guess is not None:
            votes = tally.color_votes.setdefault(label, {})
            votes[guess.key] = votes.get(guess.key, 0) + 1

    return tally


@dataclass
class Detection:
    class_id: int
    name: str
    score: float
    box: tuple[float, float, float, float]   # x, y, w, h in 640-letterbox space


@dataclass
class TagResult:
    tags: list[str] = field(default_factory=list)
    frames: int = 0
    detections: int = 0
    error: str | None = None


def decode_yolo(out: np.ndarray, conf: float = 0.25, iou: float = 0.45) -> list[Detection]:
    """Decode a (1, 84, 8400) YOLOv8 output into detections with NMS."""
    pred = out[0]
    boxes = pred[:4].T
    scores = pred[4:].T
    class_ids = scores.argmax(1)
    confs = scores.max(1)
    keep = confs > conf
    boxes, confs, class_ids = boxes[keep], confs[keep], class_ids[keep]
    if len(boxes) == 0:
        return []

    xywh = [[float(x - w / 2), float(y - h / 2), float(w), float(h)] for x, y, w, h in boxes]
    try:
        import cv2  # optional: NMS only
        idx = cv2.dnn.NMSBoxes(xywh, confs.tolist(), conf, iou)
        order = np.array(idx).flatten() if len(idx) else []
    except Exception:
        order = _nms_numpy(xywh, confs, iou)

    result = []
    for i in order:
        x, y, w, h = boxes[i]
        cid = int(class_ids[i])
        result.append(Detection(cid, COCO_NAMES[cid], float(confs[i]), (float(x), float(y), float(w), float(h))))
    return result


def _nms_numpy(boxes, scores, iou_threshold):
    """Fallback NMS when OpenCV is unavailable."""
    order = np.argsort(-scores)
    keep = []
    while order.size:
        i = int(order[0])
        keep.append(i)
        rest = order[1:]
        if not rest.size:
            break
        xx1 = np.maximum(boxes[i][0], np.array([boxes[j][0] for j in rest]))
        yy1 = np.maximum(boxes[i][1], np.array([boxes[j][1] for j in rest]))
        xx2 = np.minimum(boxes[i][0] + boxes[i][2], np.array([boxes[j][0] + boxes[j][2] for j in rest]))
        yy2 = np.minimum(boxes[i][1] + boxes[i][3], np.array([boxes[j][1] + boxes[j][3] for j in rest]))
        inter = np.clip(xx2 - xx1, 0, None) * np.clip(yy2 - yy1, 0, None)
        area_i = boxes[i][2] * boxes[i][3]
        areas = np.array([boxes[j][2] * boxes[j][3] for j in rest])
        union = area_i + areas - inter
        iou = inter / np.maximum(union, 1e-9)
        order = rest[iou <= iou_threshold]
    return keep


def model_identity(path: str | Path) -> str:
    """Stable cache identity for a model, including path, mtime and content."""
    resolved = Path(path).resolve()
    stat = resolved.stat()
    digest = hashlib.sha256()
    with resolved.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return (
        f"{resolved}:{stat.st_size}:{stat.st_mtime_ns}:{digest.hexdigest()}"
    )


class Detector:
    """Thin wrapper over an ONNX Runtime session. Thread-safe for `run` calls."""

    def __init__(self, model_path: str | Path, threads: int = 2, conf: float = 0.25,
                 iou: float = 0.45, device: str = "auto"):
        if np is None:
            raise RuntimeError("AI tagging needs numpy: pip install numpy onnxruntime")
        import onnxruntime as ort

        model_path = Path(model_path)
        if not model_path.is_file():
            raise FileNotFoundError(f"model not found: {model_path}")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, threads)
        opts.inter_op_num_threads = 1
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.requested_device = gpu.normalize_device(device)
        providers: list = gpu.session_providers(self.requested_device)
        if providers[0] == "DmlExecutionProvider":
            # Pin the adapter the settings page showed; hybrid laptops can
            # otherwise land on the iGPU while the UI names the discrete GPU.
            providers = [
                ("DmlExecutionProvider", {
                    "device_id": gpu.dml_device_id(self.requested_device),
                }),
                "CPUExecutionProvider",
            ]
        try:
            self.session = ort.InferenceSession(
                str(model_path), opts, providers=providers
            )
        except Exception:
            if providers[0] == "CPUExecutionProvider":
                raise
            logger.warning(
                "DirectML session failed; falling back to CPU", exc_info=True
            )
            self.session = ort.InferenceSession(
                str(model_path), opts, providers=["CPUExecutionProvider"]
            )
        self.providers = self.session.get_providers()
        self.input_name = self.session.get_inputs()[0].name
        self.conf = conf
        self.iou = iou
        self.model_id = model_identity(model_path)

    def detect(self, frame_rgb: np.ndarray) -> list[Detection]:
        blob = frame_rgb.transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        out = self.session.run(None, {self.input_name: blob})[0]
        return decode_yolo(out, self.conf, self.iou)


def frame_timestamps(duration: float, count: int) -> list[float]:
    """Evenly spaced timestamps, avoiding the very start/end (often black)."""
    if duration <= 0 or count <= 0:
        return []
    count = max(1, count)
    return [duration * (i + 1) / (count + 1) for i in range(count)]


def run_ffmpeg_pipe(
    command: list[str],
    *,
    timeout: float,
    cancel_event: threading.Event | None,
    startupinfo,
) -> bytes | None:
    """Run a direct FFmpeg child and continuously drain both output pipes."""
    if cancel_event is not None and cancel_event.is_set():
        return None
    try:
        proc = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL, startupinfo=startupinfo,
        )
    except OSError:
        return None
    deadline = time.monotonic() + timeout
    while True:
        try:
            stdout, _stderr = proc.communicate(timeout=0.1)
            return stdout
        except subprocess.TimeoutExpired:
            expired = time.monotonic() >= deadline
            cancelled = cancel_event is not None and cancel_event.is_set()
            if not expired and not cancelled:
                continue
            try:
                proc.kill()
            except OSError:
                pass
            # FFmpeg is launched directly, without a shell, so killing it
            # closes both pipes and lets communicate's reader threads finish.
            proc.communicate()
            return None


def extract_frame(
    ffmpeg: str,
    path: str | Path,
    timestamp: float,
    timeout: float = 20.0,
    cancel_event: threading.Event | None = None,
) -> np.ndarray | None:
    """Grab one frame as 640x640 RGB through an ffmpeg pipe (no temp files)."""
    if np is None:
        return None
    vf = (
        f"scale={INPUT_SIZE}:{INPUT_SIZE}:force_original_aspect_ratio=decrease,"
        f"pad={INPUT_SIZE}:{INPUT_SIZE}:(ow-iw)/2:(oh-ih)/2:color=0x{PAD_COLOR:06x}"
    )
    cmd = [
        ffmpeg, "-v", "error", "-nostdin", "-ss", f"{timestamp:.3f}", "-i", str(path),
        "-frames:v", "1", "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    startupinfo = None
    if hasattr(subprocess, "STARTUPINFO"):   # Windows: no console flash per frame
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    data = run_ffmpeg_pipe(
        cmd, timeout=timeout, cancel_event=cancel_event, startupinfo=startupinfo
    )
    if data is None or len(data) != RAW_FRAME_BYTES:
        return None
    return np.frombuffer(data, dtype=np.uint8).reshape(INPUT_SIZE, INPUT_SIZE, 3)


def aggregate_tags(votes: dict[str, int], frames: int) -> list[str]:
    """Keep classes seen in at least half the sampled frames, ordered by votes."""
    if not votes:
        return []
    threshold = max(1, math.ceil(frames / 2)) if frames else 1
    kept = [name for name, n in votes.items() if n >= threshold]
    if not kept:
        kept = [max(votes, key=lambda name: votes[name])]
    return sorted(kept, key=lambda n: (-votes[n], n))


def tag_media(
    detector: Detector,
    ffmpeg: str,
    path: str | Path,
    duration: float,
    sample_count: int = 3,
    cancel_event: threading.Event | None = None,
    enabled_tags: set[str] | None = None,
    color_tags_enabled: bool = True,
) -> TagResult:
    """Sample frames from a video and return stable built-in tag labels."""
    frames = []
    for ts in frame_timestamps(duration, sample_count):
        if cancel_event is not None and cancel_event.is_set():
            break
        frame = extract_frame(ffmpeg, path, ts, cancel_event=cancel_event)
        if frame is not None:
            frames.append(frame)
    if not frames:
        return TagResult(error="no frames decoded")

    votes: dict[str, int] = {}
    color_votes: dict[str, dict[str, int]] = {}
    class_frames: dict[str, int] = {}
    total_det = 0
    for frame in frames:
        tally = tally_frame(
            detector.detect(frame), frame, enabled_tags, color_tags_enabled
        )
        total_det += sum(tally.votes.values())
        for label, count in tally.votes.items():
            votes[label] = votes.get(label, 0) + count
        for label, by_color in tally.color_votes.items():
            bucket = color_votes.setdefault(label, {})
            for key, count in by_color.items():
                bucket[key] = bucket.get(key, 0) + count
        for label, count in tally.class_frames.items():
            class_frames[label] = class_frames.get(label, 0) + count

    tags = aggregate_tags(votes, len(frames))
    if color_tags_enabled:
        tags.extend(color_tags.aggregate_color_tags(color_votes, class_frames, tags))
    return TagResult(tags=tags, frames=len(frames), detections=total_det)


def find_model(configured: str | None = None) -> Path | None:
    """Resolve the ONNX model: configured path, then <project>/models/*.onnx."""
    if configured:
        p = Path(configured).expanduser()
        if p.is_file():
            return p
    roots: list[Path] = []
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        # PyInstaller onefile/onedir: data files live beside the extracted
        # modules, not in the source tree.
        roots.append(Path(bundle) / "models")
    roots += [Path(__file__).resolve().parents[3] / "models", Path.cwd() / "models"]
    for root in roots:
        if not root.is_dir():
            continue
        files = sorted(root.glob("*.onnx"))
        if not files:
            continue
        preferred = [f for f in files if "fp32" in f.name.lower()] or files
        return preferred[0]
    return None
