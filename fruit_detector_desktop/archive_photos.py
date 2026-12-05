import io
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile

from scene import read_photo

PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png"}
MAX_PHOTO_BYTES = 32 * 1024 * 1024
MAX_UPLOAD_BYTES = 256 * 1024 * 1024


def open_archive(path):
    try:
        return ZipFile(path)
    except (OSError, BadZipFile) as error:
        raise ValueError("Не удалось открыть ZIP-архив.") from error


def list_archive_photos(path):
    with open_archive(path) as archive:
        return archive_photo_entries(archive)


def archive_photo_entries(archive):
    photos = []
    for index, info in enumerate(archive.infolist()):
        name = PurePosixPath(info.filename)
        if info.is_dir() or name.suffix.lower() not in PHOTO_SUFFIXES:
            continue
        if "__MACOSX" not in name.parts and not name.name.startswith("._"):
            photos.append((index, info.filename))
    if not photos:
        raise ValueError("В ZIP-архиве нет фотографий JPEG или PNG.")
    return sorted(photos, key=lambda photo: photo[1].casefold())


def read_archive_photo(path, entry):
    with open_archive(path) as archive:
        return read_archive_entry(archive, entry)


def read_archive_entry(archive, entry):
    index, filename = entry
    try:
        info = archive.infolist()[index]
        if info.filename != filename:
            raise ValueError("ZIP-архив изменился. Загрузите его ещё раз.")
        if info.file_size > MAX_PHOTO_BYTES:
            raise ValueError("Выбранное фото в архиве больше 32 МиБ.")
        with archive.open(info) as member:
            data = member.read(MAX_PHOTO_BYTES + 1)
        if len(data) > MAX_PHOTO_BYTES:
            raise ValueError("Выбранное фото в архиве больше 32 МиБ.")
    except (OSError, BadZipFile, RuntimeError, NotImplementedError, IndexError) as error:
        raise ValueError("Не удалось прочитать выбранное фото из ZIP-архива.") from error
    return read_photo(io.BytesIO(data))
