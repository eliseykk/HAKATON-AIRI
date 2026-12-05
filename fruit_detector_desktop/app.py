import os
from pathlib import Path

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr

from archive_photos import (
    MAX_PHOTO_BYTES, MAX_UPLOAD_BYTES, list_archive_photos, read_archive_photo,
)
from detector import CLASSES, NAMES, sample_scene
from nutrition import KEYS, calculate_nutrition
from scene import analyze_photo, analyze_scene, make_scene, render_photo
from settings import add_model_arguments, load_detector
from storage import SceneStore

HEADERS = ["Фрукт", "Количество"]
NUTRITION_HEADERS = ["Фрукт", "Масса, г", "Ккал", "Б, г", "Ж, г", "У, г"]
LABELS = dict(zip(CLASSES, NAMES, strict=True))
CSS = """
.gradio-container { max-width: 1160px !important; }
#intro { padding: 18px 0 8px; }
#intro h1 { font-size: clamp(2rem, 3.8vw, 3rem); letter-spacing: -.04em; }
#recognition-actions { align-items: center; }
#recognize-button { flex: 1 1 155px; min-width: 0; }
#example-button { flex: 0 0 auto; width: auto; min-width: 0; }
#recognition-status.result-error textarea {
    color: #b91c1c;
    border-color: #ef4444;
    background: #fef2f2;
}
"""


def scene_summary(image_png, result):
    counts = [[label, result["counts"][key]] for key, label in LABELS.items()]
    if result["mode"] == "example":
        status = "Учебный пример. Рамки и уверенность заданы заранее."
    elif result["mode"] == "upload_only":
        status = "Фото загружено. Подключите веса для распознавания."
        counts = [[label, "—"] for label in NAMES]
    else:
        count = len(result["detections"])
        found = f"Найдено объектов: {count}" if count else "Фрукты не обнаружены"
        status = f'{found}. Инференс: {result["inference_ms"]:.0f} мс.'
    return render_photo(image_png, result), counts, status


def nutrition_summary(nutrition):
    if nutrition is None:
        return [], ""
    rows = [
        [LABELS[item["class"]], item["mass_g"], *(item["values"][key] for key in KEYS)]
        for item in nutrition["items"]
    ]
    rows.append(["Итого по введённым массам", "", *(nutrition["total"][key] for key in KEYS)])
    links = ", ".join(
        f'[{LABELS[item["class"]]}]({item["source"]})' for item in nutrition["items"]
    )
    return rows, f"Оценка по USDA FoodData Central на 100 г съедобной части. {links}."


def build_app(store, detector=None):
    def clear_result(message="", preview=None):
        status_value = f"Ошибка. {message}" if message else ""
        status_classes = ["result-error"] if message else []
        return (
            preview, None, [], gr.update(value=status_value, elem_classes=status_classes),
            None, gr.update(interactive=False), "",
            *([None] * len(CLASSES)), [], "",
        )

    def show_scene(scene):
        image = scene["image_png"]
        original = render_photo(image, {"detections": []})
        annotated, counts, status = scene_summary(image, scene["result"])
        return (
            original, annotated, counts, gr.update(value=status, elem_classes=[]), scene,
            gr.update(interactive=True), "", *([None] * len(CLASSES)), [], "",
        )

    def analyze(path, album):
        try:
            if path and Path(path).suffix.lower() == ".zip":
                if album is None or album["path"] != path:
                    album = {"path": path, "photos": list_archive_photos(path), "position": 0}
                entry = album["photos"][album["position"]]
                return show_scene(analyze_photo(read_archive_photo(path, entry), entry[1], detector))
            if path and Path(path).stat().st_size > MAX_PHOTO_BYTES:
                raise ValueError("Выберите фото размером до 32 МиБ.")
            return show_scene(analyze_scene(path, detector))
        except OSError:
            return clear_result("Не удалось открыть загруженный файл.")
        except (ValueError, RuntimeError) as error:
            return clear_result(str(error))

    def display_archive(album):
        position = album["position"]
        photos = album["photos"]
        entry = photos[position]
        try:
            result = clear_result(preview=read_archive_photo(album["path"], entry))
        except ValueError as error:
            result = clear_result(str(error))
        return (
            *result, album, gr.update(visible=True), f"{position + 1} / {len(photos)} · {entry[1]}",
            gr.update(interactive=position > 0),
            gr.update(interactive=position + 1 < len(photos)),
        )

    def open_upload(path):
        if path and Path(path).suffix.lower() == ".zip":
            try:
                photos = list_archive_photos(path)
            except ValueError as error:
                return (*clear_result(str(error)), None, gr.update(visible=False), "",
                        gr.update(interactive=False), gr.update(interactive=False))
            return display_archive({"path": path, "photos": photos, "position": 0})
        return (*clear_result(), None, gr.update(visible=False), "",
                gr.update(interactive=False), gr.update(interactive=False))

    def move_photo(album, step):
        if album is None:
            return open_upload(None)
        position = min(max(album["position"] + step, 0), len(album["photos"]) - 1)
        return display_archive({**album, "position": position})

    def show_example():
        image, detections = sample_scene()
        return show_scene(make_scene("учебный_пример.png", image, detections, "example"))

    def get_nutrition(masses):
        try:
            return calculate_nutrition(dict(zip(CLASSES, masses, strict=True)))
        except ValueError as error:
            raise gr.Error(str(error)) from error

    def save_scene(scene, *masses):
        if scene is None:
            raise gr.Error("Сначала обработайте фото или откройте учебный пример.")
        result = {**scene["result"], "nutrition": get_nutrition(masses)}
        scene_id = store.save({**scene, "result": result})
        return f"Сцена №{scene_id} сохранена.", gr.update(choices=store.choices(), value=None)

    def open_scene(scene_id):
        stored = store.get(scene_id)
        if stored is None:
            return None, [], "", [], "", None
        image_png, result = stored
        return (*scene_summary(image_png, result), *nutrition_summary(result.get("nutrition")), None)

    def export_selected(scene_id):
        if scene_id is None:
            raise gr.Error("Выберите запись из истории.")
        path = store.export(scene_id)
        if path is None:
            raise gr.Error("Запись не найдена. Обновите список.")
        return path

    with gr.Blocks(title="Детектор фруктов", css=CSS, theme=gr.themes.Soft(primary_hue="green")) as app:
        current_scene = gr.State()
        current_album = gr.State()
        gr.Markdown("# Детектор фруктов", elem_id="intro")
        with gr.Tab("Распознавание"):
            with gr.Row():
                upload = gr.File(
                    label="Фото или ZIP-архив", file_types=[".jpg", ".jpeg", ".png", ".zip"],
                    type="filepath",
                )
                with gr.Column(), gr.Row(elem_id="recognition-actions"):
                    analyze_button = gr.Button(
                        "Распознать фрукты", variant="primary", elem_id="recognize-button",
                    )
                    example_button = gr.Button(
                        "Учебный пример", size="sm", variant="secondary",
                        elem_id="example-button", visible=detector is None,
                    )
            with gr.Row(visible=False) as archive_navigation:
                previous_photo = gr.Button("Назад", size="sm", interactive=False)
                archive_position = gr.Textbox(label="Кадр из архива", interactive=False, scale=4)
                next_photo = gr.Button("Вперёд", size="sm", interactive=False)
            with gr.Row(equal_height=False):
                with gr.Column(scale=1, min_width=0):
                    counts = gr.Dataframe(
                        headers=HEADERS, datatype=["str", "str"], max_height=220, interactive=False,
                    )
                with gr.Column(scale=1, min_width=0):
                    status = gr.Textbox(
                        label="Результат", elem_id="recognition-status",
                        lines=3, max_lines=6, interactive=False,
                    )
            with gr.Row():
                original = gr.Image(label="Исходное фото", interactive=False)
                output = gr.Image(label="Фото с рамками", interactive=False)
            gr.Markdown("### КБЖУ\nВведите общую массу съедобной части каждого фрукта. Пустые поля пропускаются.")
            with gr.Row():
                masses = [gr.Number(label=f"{label}, г", value=None, minimum=0) for label in NAMES]
            calculate_button = gr.Button("Рассчитать КБЖУ")
            nutrition_table = gr.Dataframe(headers=NUTRITION_HEADERS, interactive=False)
            nutrition_source = gr.Markdown()
            with gr.Row():
                save_button = gr.Button("Сохранить в историю", interactive=False)
                save_status = gr.Textbox(label="Сохранение", lines=3, max_lines=6, interactive=False)
        with gr.Tab("История"):
            with gr.Row():
                with gr.Column():
                    entries = gr.Dropdown(label="Сохранённые сцены", choices=store.choices())
                    with gr.Row():
                        refresh = gr.Button("Обновить список")
                        open_button = gr.Button("Открыть", variant="primary")
                    history_status = gr.Textbox(label="Результат", lines=3, max_lines=6, interactive=False)
                    history_counts = gr.Dataframe(headers=HEADERS, interactive=False)
                    with gr.Row():
                        export_one = gr.Button("JSON записи")
                        export_all = gr.Button("JSON всей истории")
                    export_file = gr.File(label="Скачать", interactive=False)
                history_image = gr.Image(label="Сохранённая сцена", interactive=False)
            history_nutrition = gr.Dataframe(headers=NUTRITION_HEADERS, interactive=False)
            history_source = gr.Markdown()

        result_outputs = [
            original, output, counts, status, current_scene, save_button, save_status,
            *masses, nutrition_table, nutrition_source,
        ]
        archive_outputs = [
            *result_outputs, current_album, archive_navigation, archive_position,
            previous_photo, next_photo,
        ]
        analyze_button.click(
            analyze, [upload, current_album], result_outputs,
            api_name="analyze", concurrency_id="recognition",
        )
        example_button.click(
            show_example, outputs=result_outputs, api_name="example", concurrency_id="recognition",
        )
        upload.change(
            open_upload, upload, archive_outputs, api_name="open_upload", concurrency_id="recognition",
        )
        previous_photo.click(
            lambda album: move_photo(album, -1), current_album, archive_outputs,
            api_name="previous_photo", concurrency_id="recognition",
        )
        next_photo.click(
            lambda album: move_photo(album, 1), current_album, archive_outputs,
            api_name="next_photo", concurrency_id="recognition",
        )
        calculate_button.click(
            lambda *values: nutrition_summary(get_nutrition(values)),
            masses, [nutrition_table, nutrition_source], api_name="nutrition",
        )
        save_button.click(save_scene, [current_scene, *masses], [save_status, entries], api_name="save")
        refresh.click(lambda: gr.update(choices=store.choices(), value=None), outputs=entries)
        app.load(lambda: gr.update(choices=store.choices()), outputs=entries)
        history_outputs = [
            history_image, history_counts, history_status, history_nutrition, history_source, export_file,
        ]
        open_button.click(open_scene, entries, history_outputs, api_name="open_scene")
        entries.input(lambda: (None, [], "", [], "", None), outputs=history_outputs)
        export_one.click(export_selected, entries, export_file, api_name="export_scene")
        export_all.click(store.export, outputs=export_file, api_name="export_history")
    return app


def prepare_app(args):
    detector = load_detector(args)
    default_data = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    store = SceneStore(args.data_dir or default_data / "FruitDetector" / ("model" if detector else "demo"))
    export_dir = store.data_dir / "exports"
    export_dir.mkdir(exist_ok=True)
    return build_app(store, detector), export_dir


def start_app(*, desktop=False):
    import argparse

    parser = argparse.ArgumentParser(description="Детектор фруктов")
    add_model_arguments(parser)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--port", type=int, default=None if desktop else 7860)
    args = parser.parse_args()
    try:
        app, export_dir = prepare_app(args)
    except (ValueError, OSError, ImportError) as error:
        parser.exit(1, f"{error}\n")
    return app.launch(
        server_name="127.0.0.1", server_port=args.port, share=False, max_file_size=MAX_UPLOAD_BYTES,
        allowed_paths=[str(export_dir)], prevent_thread_lock=desktop,
    ), app


if __name__ == "__main__":
    start_app()
