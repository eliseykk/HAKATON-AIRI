import io
from collections import Counter
from pathlib import Path
from time import perf_counter

from PIL import Image, ImageOps

from detector import CLASSES, Detection, annotate


def read_photo(path):
    if not path:
        raise ValueError("Сначала загрузите JPEG или PNG.")
    try:
        with Image.open(path) as source:
            if source.format not in {"JPEG", "PNG"}:
                raise ValueError("Поддерживаются только JPEG и PNG.")
            if source.width * source.height > 32_000_000:
                raise ValueError("Выберите фото размером до 32 мегапикселей.")
            return ImageOps.exif_transpose(source).convert("RGB")
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("Не удалось прочитать изображение.") from error


def analyze_scene(path, detector, *, save_image=True):
    return analyze_photo(read_photo(path), Path(path).name, detector, save_image=save_image)


def analyze_photo(image, filename, detector, *, save_image=True):
    if detector is None:
        return make_scene(filename, image, [], "upload_only", save_image=save_image)
    start = perf_counter()
    detections = detector.predict(image)
    elapsed_ms = (perf_counter() - start) * 1000
    return make_scene(filename, image, detections, "rfdetr", elapsed_ms, save_image=save_image)


def detection_summary(rows):
    counts = Counter(row["class"] for row in rows)
    return {"counts": {name: counts[name] for name in CLASSES}, "detections": rows}


def make_scene(filename, image, detections, mode, elapsed_ms=None, *, save_image=True):
    rows = [
        {"class_id": d.class_id, "class": CLASSES[d.class_id],
         "confidence": d.confidence, "bbox_xyxy": list(d.xyxy)}
        for d in detections
    ]
    scene = {
        "filename": filename,
        "result": {
            "mode": mode,
            "image_size": {"width": image.width, "height": image.height},
            "inference_ms": elapsed_ms,
            **detection_summary(rows),
        },
    }
    if save_image:
        image_buffer = io.BytesIO()
        image.save(image_buffer, format="PNG")
        scene["image_png"] = image_buffer.getvalue()
    return scene


def render_photo(image_png, result):
    with Image.open(io.BytesIO(image_png)) as source:
        detections = [
            Detection(row["class_id"], row["confidence"], tuple(row["bbox_xyxy"]))
            for row in result["detections"]
        ]
        return annotate(source, detections)
