from dataclasses import dataclass
from math import isfinite

from PIL import Image, ImageDraw, ImageFont

CLASSES = ("apple", "banana", "pear", "orange")
NAMES = ("Яблоко", "Банан", "Груша", "Апельсин")
COLORS = ("#d5244d", "#8a6700", "#227a47", "#c54e00")


@dataclass(frozen=True)
class Detection:
    class_id: int
    confidence: float | None
    xyxy: tuple[float, float, float, float]


def sample_scene():
    image = Image.new("RGB", (880, 480), "#efe6d6")
    draw = ImageDraw.Draw(image)
    draw.ellipse((118, 125, 309, 320), fill="#a93849")
    draw.ellipse((535, 124, 735, 324), fill="#da782f")
    draw.line((210, 131, 224, 105), fill="#60422e", width=9)
    draw.ellipse((215, 101, 258, 119), fill="#547145")
    return image, [
        Detection(0, 0.96, (118, 101, 310, 321)),
        Detection(3, 0.91, (535, 124, 736, 325)),
    ]


def clean_detections(detections, image):
    width, height = image.size
    result = []
    for detection in detections:
        x1, y1, x2, y2 = detection.xyxy
        if not all(isfinite(value) for value in detection.xyxy):
            continue
        if detection.confidence is not None and not isfinite(detection.confidence):
            continue
        x1, x2 = max(0, x1), min(width, x2)
        y1, y2 = max(0, y1), min(height, y2)
        if x1 < x2 and y1 < y2:
            result.append(Detection(detection.class_id, detection.confidence, (x1, y1, x2, y2)))
    return result


def annotate(image, detections):
    preview = image.copy()
    preview.thumbnail((1600, 1600))
    scale_x = preview.width / image.width
    scale_y = preview.height / image.height
    draw = ImageDraw.Draw(preview)
    width = max(2, round(max(preview.size) / 300))
    font = ImageFont.load_default(size=max(13, round(max(preview.size) / 58)))
    for detection in sorted(detections, key=lambda item: item.confidence if item.confidence is not None else 1.0):
        i = detection.class_id
        x1, y1, x2, y2 = detection.xyxy
        x1, x2 = round(x1 * scale_x), min(preview.width - 1, round(x2 * scale_x))
        y1, y2 = round(y1 * scale_y), min(preview.height - 1, round(y2 * scale_y))
        x1, y1 = min(x1, x2), min(y1, y2)
        draw.rectangle((x1, y1, x2, y2), outline=COLORS[i], width=width)
        score = "manual" if detection.confidence is None else f"{detection.confidence:.0%}"
        label = f"{CLASSES[i]}  {score}"
        label_width = round(draw.textlength(label, font=font)) + 12
        label_height = font.size + 10
        left = max(0, min(x1, preview.width - label_width))
        top = max(0, y1 - label_height)
        draw.rectangle((left, top, left + label_width, top + label_height), fill=COLORS[i])
        draw.text((left + 6, top + 5), label, font=font, fill="white", anchor="lt")
    return preview


class RFDetector:
    def __init__(self, weights, variant, device, threshold, class_id_base):
        import rfdetr

        model_class = getattr(rfdetr, f"RFDETR{variant}")
        self.model = model_class(pretrain_weights=str(weights), device=device)
        self.threshold = threshold
        self.class_id_base = class_id_base

    def predict(self, image):
        result = self.model.predict(image, threshold=self.threshold)
        detections = []
        for box, class_id, confidence in zip(result.xyxy, result.class_id, result.confidence, strict=True):
            raw_id = int(class_id)
            i = raw_id - self.class_id_base
            if not 0 <= i < len(CLASSES):
                raise ValueError(f"Модель вернула class_id={raw_id}. Проверьте порядок и базу ID классов.")
            detections.append(Detection(i, float(confidence), tuple(map(float, box))))
        return clean_detections(detections, image)
