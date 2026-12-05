import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from scene import analyze_scene
from settings import add_model_arguments, load_detector


def run_batch(folder, output, detector):
    photos = sorted(
        path for path in folder.rglob("*")
        if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )
    if not photos:
        raise ValueError(f"В папке нет JPEG или PNG: {folder}")

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False)
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write("[\n")
            for i, photo in enumerate(photos):
                try:
                    scene = analyze_scene(photo, detector, save_image=False)
                except (ValueError, RuntimeError) as error:
                    raise ValueError(f"{photo}: {error}") from error
                record = {**scene["result"], "filename": photo.relative_to(folder).as_posix()}
                if i:
                    temporary.write(",\n")
                json.dump(record, temporary, ensure_ascii=False, allow_nan=False)
            temporary.write("\n]\n")
        temporary_path.replace(output)
    finally:
        temporary_path.unlink(missing_ok=True)
    return len(photos)


def main():
    parser = argparse.ArgumentParser(description="Пакетный прогон RF-DETR")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    add_model_arguments(parser)
    args = parser.parse_args()
    if not args.folder.is_dir():
        parser.error(f"Папка не найдена: {args.folder}")
    try:
        detector = load_detector(args, required=True)
        count = run_batch(args.folder, args.output, detector)
    except (ValueError, OSError, ImportError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Обработано фото: {count}. Результаты: {args.output}")


if __name__ == "__main__":
    main()
