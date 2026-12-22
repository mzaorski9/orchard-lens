from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ultralytics import YOLO


@dataclass(frozen=True, slots=True)
class PredictedDetection:
    class_id: int
    confidence: float
    x_min: float
    y_min: float
    x_max: float
    y_max: float


@dataclass(frozen=True, slots=True)
class ImagePrediction:
    detections: tuple[PredictedDetection, ...]

    @property
    def apple_count(self) -> int:
        """Count the detection boxes accepted for this prediction."""
        return len(self.detections)


class AppleDetector:
    def __init__(
        self,
        model_path: Path,
        confidence_threshold: float,
        nms_iou_threshold: float,
        image_size: int,
    ) -> None:
        """Load the YOLO checkpoint and keep the settings for prediction."""
        if not model_path.is_file():
            raise FileNotFoundError(f"YOLO model was not found: {model_path}")

        self.model = YOLO(str(model_path))
        self.confidence_threshold = confidence_threshold
        self.nms_iou_threshold = nms_iou_threshold
        self.image_size = image_size

    def predict(self, image_path: Path) -> ImagePrediction:
        """Run YOLO on one photo and return its valid normalized detection boxes."""
        results = self.model.predict(
            source=str(image_path),
            conf=self.confidence_threshold,
            iou=self.nms_iou_threshold,
            imgsz=self.image_size,
            verbose=False,
        )

        if not results or results[0].boxes is None:
            return ImagePrediction(detections=())

        boxes = results[0].boxes
        coordinates = boxes.xyxyn.cpu().tolist()    # xyxyn - normalized coords
        confidences = boxes.conf.cpu().tolist()
        class_ids = boxes.cls.cpu().tolist()
        detections: list[PredictedDetection] = []

        for coordinate, confidence, class_id in zip(
            coordinates,
            confidences,
            class_ids,
            strict=True,
        ):
            x_min, y_min, x_max, y_max = (
                min(1.0, max(0.0, float(value))) for value in coordinate
            ) # prevents boxes out of image frame (negative values of coords)

            if x_max <= x_min or y_max <= y_min:
                continue

            detections.append(
                PredictedDetection(
                    class_id=int(class_id),
                    confidence=float(confidence),
                    x_min=x_min,
                    y_min=y_min,
                    x_max=x_max,
                    y_max=y_max,
                )
            )

        return ImagePrediction(detections=tuple(detections))


@lru_cache
def get_detector(
    model_path: Path,
    confidence_threshold: float,
    nms_iou_threshold: float,
    image_size: int,
) -> AppleDetector:
    """Reuse a YOLO detector cached for the requested model and settings."""
    return AppleDetector(
        model_path=model_path,
        confidence_threshold=confidence_threshold,
        nms_iou_threshold=nms_iou_threshold,
        image_size=image_size,
    )
