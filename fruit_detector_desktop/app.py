import io
import os
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import uuid4

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr
from PIL import Image

from archive_photos import (
    MAX_PHOTO_BYTES, MAX_UPLOAD_BYTES, list_archive_photos, read_archive_photo,
)
from batch import BATCH_HEADERS, recognize_archive, write_archive_csv
from detector import CLASSES, NAMES, sample_scene
from nutrition import CATALOG, KEYS, calculate_nutrition
from scene import analyze_photo, make_scene, read_photo, render_photo
from settings import add_model_arguments, load_detector
from storage import SceneStore

APP_TITLE = "Фруктозка"
HEADERS = ["Фрукт", "Количество"]
NUTRITION_HEADERS = ["Фрукт", "Масса, г", "Ккал", "Б, г", "Ж, г", "У, г"]
LABELS = dict(zip(CLASSES, NAMES, strict=True))
REFERENCE_MASSES = tuple(CATALOG[name]["medium_mass_g"] for name in CLASSES)
HISTORY_PAGE_SIZE = 8
THEME = gr.themes.Soft(primary_hue="pink", secondary_hue="purple").set(
    color_accent="#a2446d",
    color_accent_soft="#fae9f1",
    block_label_background_fill="#fae9f1",
    block_label_text_color="#733451",
    block_title_text_color="#733451",
    button_primary_background_fill="#76519e",
    button_primary_background_fill_hover="#624185",
    button_secondary_background_fill="#f9edf4",
    button_secondary_background_fill_hover="#f4e3ef",
    checkbox_label_background_fill_selected="#76519e",
    checkbox_background_color_selected="#624185",
)
CSS = """
.gradio-container { max-width: 1320px !important; }
#intro { padding: 18px 0 8px; }
#intro h1 { font-size: clamp(2rem, 3.8vw, 3rem); letter-spacing: -.04em; }
#workspace { align-items: flex-start; }
#photo-viewer img { object-fit: contain; }
#frame-arrows button { flex: 1 1 0; min-width: 0; }
#nutrition-options { align-items: flex-end; }
#nutrition-options button { flex: 0 0 auto; }
.weight-field input[type="number"]:enabled {
    min-height: 42px;
    background: #fff;
    border: 1px solid #aa8abc;
}
.dark .weight-field input[type="number"]:enabled {
    background: var(--input-background-fill);
}
.weight-field input[type="number"]:enabled:focus {
    border-color: #76519e;
    box-shadow: 0 0 0 2px #76519e;
}
.weight-field input[type="number"]:enabled:out-of-range {
    border-color: var(--error-border-color);
}
#frame-results-heading h2 {
    margin: 0;
    font-size: 1.05rem;
    line-height: 1.35;
}
#frame-counts td:nth-child(2) [data-editable="false"] {
    font-size: 1.12rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
}
#history-pages button { flex: 1 1 0; min-width: 0; }
#history-gallery .caption-label { white-space: pre-line; }
#recognition-status.result-error textarea {
    color: #b91c1c;
    border-color: #ef4444;
    background: #fef2f2;
}
"""


def scene_summary(image_png, result):
    counts = [[label, result["counts"][key]] for key, label in LABELS.items()]
    if result.get("edited"):
        status = f'Рамок после ручной правки: {len(result["detections"])}.'
    elif result["mode"] == "example":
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
    rows.append(["Итого", "", *(nutrition["total"][key] for key in KEYS)])
    total_style = "background-color: #fae9f1; color: #572742; font-weight: 700"
    styling = [[""] * len(NUTRITION_HEADERS) for _ in nutrition["items"]]
    styling.append([total_style] * len(NUTRITION_HEADERS))
    table = {"data": rows, "headers": NUTRITION_HEADERS, "metadata": {"styling": styling}}
    links = ", ".join(
        f'[{LABELS[item["class"]]}]({item["source"]})' for item in nutrition["items"]
    )
    return table, f"Оценка по USDA FoodData Central на 100 г съедобной части. {links}."


def build_app(store, detector=None):
    def frame_navigation(album):
        photos = album["photos"] if album else []
        position = album["position"] if album else 0
        names = [entry[1] for entry in photos] if album and album["zip"] else [
            Path(path).name for path in photos
        ]
        choices = [(f"{i + 1} · {name}", str(i)) for i, name in enumerate(names)]
        return (
            album, gr.update(visible=len(photos) > 1),
            gr.update(choices=choices, value=str(position) if photos else None),
            gr.update(interactive=position > 0),
            gr.update(interactive=position + 1 < len(photos)),
        )

    def read_upload(path):
        if path and Path(path).stat().st_size > MAX_PHOTO_BYTES:
            raise ValueError("Выберите фото размером до 32 МиБ.")
        return read_photo(path)

    def clear_result(message="", preview=None):
        status_value = f"Ошибка. {message}" if message else ""
        status_classes = ["result-error"] if message else []
        return (
            preview, preview, [], gr.update(value=status_value, elem_classes=status_classes),
            None, gr.update(interactive=False), "",
            *([None] * len(CLASSES)), [], "", gr.update(value="marked", visible=False),
        )

    def show_scene(scene):
        image = scene["image_png"]
        original = render_photo(image, {"detections": []})
        annotated, counts, status = scene_summary(image, scene["result"])
        return (
            original, annotated, counts, gr.update(value=status, elem_classes=[]), scene,
            gr.update(interactive=True), "", *([None] * len(CLASSES)), [], "",
            gr.update(value="marked", visible=True),
        )

    def analyze(path, album):
        try:
            if path and Path(path).suffix.lower() == ".zip":
                if album is None or album["path"] != path:
                    album = {"path": path, "zip": True, "photos": list_archive_photos(path), "position": 0}
                entry = album["photos"][album["position"]]
                return show_scene(analyze_photo(read_archive_photo(path, entry), entry[1], detector))
            if album and album["path"] == path and not album["zip"]:
                path = album["photos"][album["position"]]
            image = read_upload(path)
            return show_scene(analyze_photo(image, Path(path).name, detector))
        except OSError:
            return clear_result("Не удалось открыть загруженный файл.")
        except (ValueError, RuntimeError) as error:
            return clear_result(str(error))

    def display_archive(album):
        position = album["position"]
        entry = album["photos"][position]
        try:
            preview = read_archive_photo(album["path"], entry) if album["zip"] else read_upload(entry)
            result = clear_result(preview=preview)
        except (ValueError, OSError) as error:
            result = clear_result(str(error))
        return (*result, *frame_navigation(album))

    def open_upload(path):
        album = None
        try:
            if path and Path(path).suffix.lower() == ".zip":
                photos = list_archive_photos(path)
                return display_archive({"path": path, "zip": True, "photos": photos, "position": 0})
            result = clear_result(preview=read_upload(path) if path else None)
            if path:
                album = {"path": path, "zip": False, "photos": [path], "position": 0}
        except OSError:
            result = clear_result("Не удалось открыть загруженный файл.")
        except ValueError as error:
            result = clear_result(str(error))
        return (*result, *frame_navigation(album))

    def move_photo(album, step):
        if album is None:
            return open_upload(None)
        position = min(max(album["position"] + step, 0), len(album["photos"]) - 1)
        return display_archive({**album, "position": position})

    def open_upload_with_report(path):
        is_zip = bool(path) and Path(path).suffix.lower() == ".zip"
        result = open_upload(path)
        return (
            *result, gr.update(visible=False), "", [], None,
            gr.update(visible=result[0] is not None and not is_zip), gr.update(visible=is_zip),
        )

    def add_photos(photos, album):
        if not album or album["zip"]:
            raise gr.Error("Сначала загрузите отдельное фото.")
        files = list(dict.fromkeys([*album["photos"], *(photos or [])]))
        return (*frame_navigation({**album, "photos": files}), None)

    def select_frame(album, position):
        if not album or position is None or not 0 <= int(position) < len(album["photos"]):
            raise gr.Error("Выберите кадр из списка.")
        return display_archive({**album, "position": int(position)})

    def select_view(scene, view, preview):
        if scene is None:
            return preview
        result = scene["result"] if view == "marked" else {"detections": []}
        return render_photo(scene["image_png"], result)

    def open_report_row(album, evt: gr.SelectData):
        return (*select_frame(album, evt.index[0]), gr.update(selected="frames"))

    def analyze_archive(path, progress=gr.Progress()):
        if not path or Path(path).suffix.lower() != ".zip":
            return "Сначала загрузите ZIP-архив.", [], None
        try:
            rows, failures = recognize_archive(
                path, detector, track=lambda photos: progress.tqdm(photos, desc="Распознавание архива"),
            )
        except ValueError as error:
            return str(error), [], None

        status = f"Обработано фото: {len(rows) - failures} из {len(rows)}. Ошибок: {failures}."
        report = store.data_dir / "exports" / f"archive_{uuid4().hex}.csv"
        try:
            write_archive_csv(report, rows)
        except OSError:
            return f"{status} Не удалось сохранить CSV.", rows, None
        return status, rows, str(report)

    def show_example():
        image, detections = sample_scene()
        return show_scene(make_scene("учебный_пример.png", image, detections, "example"))

    def has_recognized_counts(scene):
        return scene is not None and (scene["result"]["mode"] != "upload_only" or scene["result"].get("edited"))

    def get_nutrition(scene, masses, weight_mode):
        amounts = dict(zip(CLASSES, masses, strict=True))
        if weight_mode == "per_fruit":
            if not has_recognized_counts(scene):
                return None
            counts = scene["result"]["counts"]
            amounts = {
                name: mass * counts[name] for name, mass in amounts.items()
                if mass is not None and counts[name] > 0
            }
        try:
            return calculate_nutrition(amounts)
        except ValueError as error:
            raise gr.Error(str(error)) from error

    def preview_nutrition(scene, apple=None, banana=None, pear=None, orange=None, weight_mode="total",
                          apple_medium=REFERENCE_MASSES[0], banana_medium=REFERENCE_MASSES[1],
                          pear_medium=REFERENCE_MASSES[2], orange_medium=REFERENCE_MASSES[3]):
        masses = (apple, banana, pear, orange) if weight_mode == "total" else (
            apple_medium, banana_medium, pear_medium, orange_medium,
        )
        if weight_mode == "per_fruit" and not has_recognized_counts(scene):
            return [], "Сначала распознайте фрукты на текущем фото."
        if all(mass is None for mass in masses):
            return [], "Введите массу хотя бы для одного фрукта."
        try:
            nutrition = get_nutrition(scene, masses, weight_mode)
        except gr.Error as error:
            return [], error.message
        if nutrition is None and weight_mode == "per_fruit":
            return [], "На этом кадре нет фруктов тех видов, для которых указан вес."
        return nutrition_summary(nutrition)

    def show_nutrition_mode(scene, apple, banana, pear, orange, mode, *portions):
        manual = mode == "total"
        return (gr.update(visible=manual), gr.update(visible=not manual),
                *preview_nutrition(scene, apple, banana, pear, orange, mode, *portions))

    def refresh_reference_nutrition(scene, apple, banana, pear, orange, mode, *portions):
        if mode == "per_fruit":
            return preview_nutrition(scene, apple, banana, pear, orange, mode, *portions)
        return gr.skip(), gr.skip()

    def save_scene(scene, apple=None, banana=None, pear=None, orange=None, weight_mode="total",
                   apple_medium=REFERENCE_MASSES[0], banana_medium=REFERENCE_MASSES[1],
                   pear_medium=REFERENCE_MASSES[2], orange_medium=REFERENCE_MASSES[3]):
        if scene is None:
            raise gr.Error("Сначала обработайте фото или откройте учебный пример.")
        masses = (apple, banana, pear, orange) if weight_mode == "total" else (
            apple_medium, banana_medium, pear_medium, orange_medium,
        )
        nutrition = get_nutrition(scene, masses, weight_mode)
        result = {**scene["result"], "nutrition": nutrition}
        scene_id = store.save({**scene, "result": result})
        return f"Сцена №{scene_id} сохранена."

    def history_date(result):
        return datetime.fromisoformat(result["saved_at"]).strftime("%d.%m.%Y · %H:%M")

    def load_history(page=0):
        cards = []
        scene_ids = []
        has_more = False
        with closing(store.recent(limit=HISTORY_PAGE_SIZE + 1, offset=page * HISTORY_PAGE_SIZE)) as records:
            for image_png, result in records:
                if len(cards) == HISTORY_PAGE_SIZE:
                    has_more = True
                    break
                with Image.open(io.BytesIO(image_png)) as source:
                    source.thumbnail((320, 240))
                    preview = source.convert("RGB")
                nutrition = result.get("nutrition")
                summary = "Без расчёта КБЖУ"
                if nutrition is not None:
                    kcal = f'{nutrition["total"]["kcal"]:g}'.replace(".", ",")
                    summary = f"{kcal} ккал"
                cards.append((preview, f"{summary}\n{history_date(result)}"))
                scene_ids.append(result["id"])
        return (
            gr.update(value=cards, visible=bool(cards), selected_index=None), scene_ids, page,
            gr.update(value="Здесь появятся сохранённые фото.", visible=not cards),
            gr.update(visible=page > 0 or has_more), gr.update(interactive=page > 0),
            f"Страница {page + 1}", gr.update(interactive=has_more),
            gr.update(visible=False), None, gr.update(value=None, visible=False),
        )

    def open_scene(scene_ids, evt: gr.SelectData):
        if not scene_ids or not 0 <= evt.index < len(scene_ids):
            return (gr.skip(),) * 9
        scene_id = scene_ids[evt.index]
        stored = store.get(scene_id)
        if stored is None:
            return (gr.update(visible=False), "", None, [], "", [], "", None,
                    gr.update(value=None, visible=False))
        image_png, result = stored
        title = f'{history_date(result)} · {result["filename"]}'
        nutrition_rows, source = nutrition_summary(result.get("nutrition"))
        return (
            gr.update(visible=True), title, *scene_summary(image_png, result), nutrition_rows,
            source or "КБЖУ для этого фото не сохранено.", scene_id, gr.update(value=None, visible=False),
        )

    def prepare_history_download(scene_id=None):
        path = store.export(scene_id)
        if path is None:
            raise gr.Error("Запись не найдена. Обновите список.")
        return gr.update(value=path, visible=True)

    def export_selected(scene_id):
        if scene_id is None:
            raise gr.Error("Выберите запись из истории.")
        return prepare_history_download(scene_id)

    with gr.Blocks(title=APP_TITLE, css=CSS, theme=THEME) as app:
        current_scene = gr.State()
        current_album = gr.State()
        history_ids = gr.State([])
        history_page = gr.State(0)
        selected_history_id = gr.State()
        gr.Markdown(f"# {APP_TITLE}", elem_id="intro")
        original = gr.Image(visible=False, interactive=False)
        with gr.Tabs(selected="frames") as tabs:
            with gr.Tab("Проверка фото", id="frames"):
                with gr.Row(elem_id="workspace"):
                    with gr.Column(scale=3, min_width=190):
                        upload = gr.File(
                            label="Фото / ZIP", file_types=[".jpg", ".jpeg", ".png", ".zip"],
                            type="filepath",
                        )
                        more_photos = gr.UploadButton(
                            "Добавить фото", file_types=[".jpg", ".jpeg", ".png"],
                            file_count="multiple", type="filepath", visible=False,
                        )
                        with gr.Group(visible=False) as archive_navigation:
                            archive_position = gr.Dropdown(label="Кадры", interactive=True)
                            with gr.Row(elem_id="frame-arrows"):
                                previous_photo = gr.Button("Назад", size="sm", interactive=False)
                                next_photo = gr.Button("Вперёд", size="sm", interactive=False)
                        analyze_all = gr.Button("Распознать весь архив", visible=False)
                        example_button = gr.Button(
                            "Учебный пример", size="sm", visible=detector is None,
                        )
                    with gr.Column(scale=8, min_width=320):
                        view_mode = gr.Radio(
                            [("С рамками", "marked"), ("Исходное фото", "original")],
                            value="marked", label="Вид фото", visible=False,
                        )
                        output = gr.Image(
                            label="Текущий кадр", interactive=False, type="pil",
                            height=430, elem_id="photo-viewer",
                        )
                    with gr.Column(scale=4, min_width=245):
                        analyze_button = gr.Button(
                            "Распознать кадр", variant="primary", elem_id="recognize-button",
                        )
                        gr.Markdown("## Найдено на фото", elem_id="frame-results-heading")
                        status = gr.Textbox(
                            label="Результат", elem_id="recognition-status",
                            lines=2, max_lines=5, interactive=False,
                        )
                        counts = gr.Dataframe(
                            headers=HEADERS, datatype=["str", "str"], max_height=220,
                            interactive=False, value=[], elem_id="frame-counts",
                        )
                        save_button = gr.Button("Сохранить в историю", interactive=False)
                        save_status = gr.Textbox(label="Сохранение", interactive=False)
                with gr.Group():
                    gr.Markdown("### КБЖУ")
                    with gr.Row(elem_id="nutrition-options"):
                        weight_mode = gr.Radio(
                            [("Средний вес одного плода", "per_fruit"), ("Общий вес", "total")],
                            value="per_fruit", label="Масса съедобной части",
                        )
                        calculate_button = gr.Button("Рассчитать КБЖУ")
                    with gr.Column() as reference_weights:
                        gr.Markdown("Подставлен справочный вес на один плод. Если знаешь вес точнее, измени его.")
                        with gr.Row():
                            portion_fields = [
                                gr.Number(
                                    label=f"{label}, г/шт.", value=mass, minimum=0,
                                    min_width=120, elem_classes=["weight-field"],
                                )
                                for label, mass in zip(NAMES, REFERENCE_MASSES, strict=True)
                            ]
                    with gr.Row(visible=False) as total_weights:
                        masses = [
                            gr.Number(label=f"{label}, г", value=None, minimum=0,
                                      min_width=120, elem_classes=["weight-field"])
                            for label in NAMES
                        ]
                    nutrition_table = gr.Dataframe(
                        headers=NUTRITION_HEADERS, interactive=False, value=[], elem_id="frame-nutrition",
                    )
                    nutrition_source = gr.Markdown()
            with gr.Tab("Итоги ZIP", id="archive", visible=False) as archive_report:
                archive_status = gr.Textbox(label="Итог по архиву", interactive=False)
                archive_table = gr.Dataframe(
                    headers=BATCH_HEADERS, datatype=["str", *("number" for _ in NAMES), "str"],
                    max_height=420, interactive=False, value=[],
                )
                archive_csv = gr.File(label="Скачать CSV", interactive=False)
            with gr.Tab("История", id="history") as history_tab:
                with gr.Row():
                    with gr.Column(scale=4, min_width=280):
                        history_empty = gr.Markdown(visible=False)
                        history_cards = gr.Gallery(
                            label="Сохранённые фото", elem_id="history-gallery", visible=False, columns=2,
                            height=530, object_fit="cover", allow_preview=False, interactive=False,
                        )
                        with gr.Row(visible=False, elem_id="history-pages") as history_pagination:
                            history_prev = gr.Button("Новее", size="sm")
                            history_page_label = gr.Markdown()
                            history_next = gr.Button("Старее", size="sm")
                    with gr.Column(scale=6, min_width=320, visible=False) as history_detail:
                        history_title = gr.Textbox(label="Запись", show_label=False, interactive=False)
                        history_image = gr.Image(label="Сохранённое фото", interactive=False, height=355)
                        history_status = gr.Textbox(label="Результат", interactive=False)
                        history_counts = gr.Dataframe(headers=HEADERS, interactive=False)
                        history_nutrition = gr.Dataframe(headers=NUTRITION_HEADERS, interactive=False)
                        history_source = gr.Markdown()
                with gr.Accordion("Экспорт", open=False):
                    with gr.Row():
                        export_one = gr.Button("JSON выбранного фото")
                        export_all = gr.Button("JSON всей истории")
                        export_file = gr.DownloadButton("Скачать JSON", visible=False, variant="primary")

        result_outputs = [
            original, output, counts, status, current_scene, save_button, save_status,
            *masses, nutrition_table, nutrition_source, view_mode,
        ]
        navigation_outputs = [
            current_album, archive_navigation, archive_position, previous_photo, next_photo,
        ]
        archive_outputs = [*result_outputs, *navigation_outputs]
        weight_inputs = [current_scene, *masses, weight_mode, *portion_fields]
        nutrition_outputs = [nutrition_table, nutrition_source]
        analyze_event = analyze_button.click(
            analyze, [upload, current_album], result_outputs,
            api_name="analyze", concurrency_id="recognition",
        )
        example_event = example_button.click(
            show_example, outputs=result_outputs, api_name="example", concurrency_id="recognition",
        )
        for event in (analyze_event, example_event):
            event.success(
                refresh_reference_nutrition, weight_inputs, nutrition_outputs,
                api_name=False, concurrency_id="recognition", show_progress="hidden",
            )
        upload.change(
            open_upload_with_report, upload,
            [*archive_outputs, archive_report, archive_status, archive_table, archive_csv, more_photos, analyze_all],
            api_name="open_upload", concurrency_id="recognition",
        )
        more_photos.upload(add_photos, [more_photos, current_album], [*navigation_outputs, more_photos],
                           api_name="add_photos", concurrency_id="recognition")
        archive_position.input(select_frame, [current_album, archive_position], archive_outputs,
                               api_name="select_frame", concurrency_id="recognition")
        analyze_all.click(
            lambda path, progress=gr.Progress(): (
                *analyze_archive(path, progress), gr.update(visible=True), gr.update(selected="archive")
            ),
            upload, [archive_status, archive_table, archive_csv, archive_report, tabs],
            api_name="analyze_archive", concurrency_id="recognition",
        )
        archive_table.select(open_report_row, current_album, [*archive_outputs, tabs],
                             api_name=False, concurrency_id="recognition")
        previous_photo.click(
            lambda album: move_photo(album, -1), current_album, archive_outputs,
            api_name="previous_photo", concurrency_id="recognition",
        )
        next_photo.click(
            lambda album: move_photo(album, 1), current_album, archive_outputs,
            api_name="next_photo", concurrency_id="recognition",
        )
        view_mode.input(select_view, [current_scene, view_mode, original], output,
                        api_name=False, concurrency_id="recognition")
        calculate_button.click(
            preview_nutrition, weight_inputs, nutrition_outputs,
            api_name="nutrition", concurrency_id="recognition",
        )
        weight_mode.input(
            show_nutrition_mode, weight_inputs, [total_weights, reference_weights, *nutrition_outputs],
            api_name=False, concurrency_id="recognition",
        )
        save_button.click(
            save_scene, weight_inputs, save_status,
            api_name="save", concurrency_id="recognition",
        )
        history_list_outputs = [
            history_cards, history_ids, history_page, history_empty, history_pagination,
            history_prev, history_page_label, history_next, history_detail, selected_history_id, export_file,
        ]
        history_outputs = [
            history_detail, history_title, history_image, history_counts, history_status,
            history_nutrition, history_source, selected_history_id, export_file,
        ]
        history_tab.select(load_history, outputs=history_list_outputs, api_name=False, concurrency_id="history")
        history_prev.click(lambda page: load_history(max(page - 1, 0)), history_page, history_list_outputs,
                           api_name=False, concurrency_id="history")
        history_next.click(lambda page: load_history(page + 1), history_page, history_list_outputs,
                           api_name=False, concurrency_id="history")
        history_cards.select(open_scene, history_ids, history_outputs, api_name=False, concurrency_id="history")
        export_one.click(export_selected, selected_history_id, export_file,
                         api_name="export_scene", concurrency_id="history")
        export_all.click(prepare_history_download, outputs=export_file,
                         api_name="export_history", concurrency_id="history")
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
