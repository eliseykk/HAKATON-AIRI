import argparse
import csv
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from archive_photos import PHOTO_SUFFIXES, archive_photo_entries, open_archive, read_archive_entry
from detector import CLASSES, NAMES
from scene import analyze_photo, analyze_scene
from settings import add_model_arguments, load_detector

BATCH_HEADERS = ["Кадр", *NAMES, "Ошибка"]


def recognize_archive(path, detector, *, track=iter):
    if detector is None:
        raise ValueError("Подключите модель для распознавания архива.")
    rows = []
    failures = 0
    with open_archive(path) as archive:
        for entry in track(archive_photo_entries(archive)):
            filename = entry[1]
            try:
                with read_archive_entry(archive, entry) as image:
                    scene = analyze_photo(image, filename, detector, save_image=False)
            except (ValueError, RuntimeError, OSError) as error:
                rows.append([filename, *([None] * len(CLASSES)), str(error)])
                failures += 1
                continue
            counts = scene["result"]["counts"]
            rows.append([filename, *(counts[name] for name in CLASSES), ""])
    return rows, failures


def write_archive_csv(output, rows):
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile(
        mode="w", encoding="utf-8-sig", newline="", dir=output.parent, delete=False,
    )
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            writer = csv.writer(temporary, delimiter=";")
            writer.writerow(BATCH_HEADERS)
            for row in rows:
                writer.writerow([
                    "'" + cell if isinstance(cell, str)
                    and cell.lstrip().startswith(("=", "+", "-", "@")) else cell
                    for cell in row
                ])
        temporary_path.replace(output)
    finally:
        temporary_path.unlink(missing_ok=True)


def run_batch(folder, output, detector):
    photos = sorted(
        path for path in folder.rglob("*")
        if path.is_file() and path.suffix.lower() in PHOTO_SUFFIXES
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
    parser.add_argument("source", type=Path, help="Папка с фото или ZIP-архив")
    parser.add_argument("--output", type=Path, required=True, help="JSON для папки или CSV для ZIP")
    add_model_arguments(parser)
    args = parser.parse_args()
    folder = args.source.is_dir()
    if not folder:
        if not args.source.is_file() or args.source.suffix.lower() != ".zip":
            parser.error(f"Не найдена папка с фото или ZIP-архив: {args.source}")
        if args.output.suffix.lower() != ".csv":
            parser.error("Для ZIP укажите файл отчёта с расширением .csv.")
    try:
        detector = load_detector(args, required=True)
        if folder:
            count = run_batch(args.source, args.output, detector)
            print(f"Обработано фото: {count}. Результаты: {args.output}")
        else:
            rows, failures = recognize_archive(args.source, detector)
            write_archive_csv(args.output, rows)
            print(f"Обработано фото: {len(rows) - failures} из {len(rows)}. Ошибок: {failures}. Результаты: {args.output}")
    except (ValueError, OSError, ImportError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
