import argparse
import json
from pathlib import Path

from detector import CLASSES, RFDetector

ROOT = Path(__file__).resolve().parent
VARIANTS = ("Nano", "Small", "Medium", "Base", "Large")


def add_model_arguments(parser):
    parser.add_argument("--config", type=Path, default=ROOT / "model.json")
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--variant", choices=VARIANTS)
    parser.add_argument("--device")
    parser.add_argument("--class-id-base", type=int, choices=[0, 1])
    parser.add_argument("--threshold", type=float)


def load_detector(args, *, required=False):
    if args.config.is_file():
        config = json.loads(args.config.read_text(encoding="utf-8-sig"))
    elif args.config == ROOT / "model.json":
        config = {}
    else:
        raise ValueError(f"Файл настроек не найден: {args.config}")
    if not isinstance(config, dict):
        raise ValueError("Настройки модели должны быть объектом JSON.")
    if config.get("classes", list(CLASSES)) != list(CLASSES):
        raise ValueError(f"Ожидаемый порядок классов: {', '.join(CLASSES)}.")
    config_weights = config.get("weights")
    weights = args.weights or (args.config.parent / config_weights if config_weights else None)
    if weights is None:
        if required:
            raise ValueError("Укажите файл весов в model.json или через --weights.")
        return None
    if not weights.is_file():
        raise ValueError(f"Файл весов не найден: {weights}")

    variant = args.variant or config.get("variant")
    base = args.class_id_base if args.class_id_base is not None else config.get("class_id_base")
    threshold = args.threshold if args.threshold is not None else config.get("threshold")
    device = args.device or config.get("device", "cpu")
    if variant not in VARIANTS or type(base) is not int or base not in (0, 1):
        raise ValueError("Укажите вариант RF-DETR и базу ID классов 0 или 1.")
    if type(threshold) not in (int, float) or not 0 <= threshold <= 1:
        raise ValueError("Укажите рабочий порог уверенности от 0 до 1.")
    return RFDetector(weights.resolve(), variant, device, threshold, base)
