import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import uuid4


class SceneStore:
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir).resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.database = self.data_dir / "scenes.sqlite3"
        with closing(self.connect()) as conn, conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS scenes (
                    id INTEGER PRIMARY KEY,
                    saved_at TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    image_png BLOB NOT NULL,
                    result_json TEXT NOT NULL
                )
            """)

    def connect(self):
        conn = sqlite3.connect(self.database)
        conn.row_factory = sqlite3.Row
        return conn

    def save(self, scene):
        saved_at = datetime.now().astimezone().isoformat(timespec="seconds")
        with closing(self.connect()) as conn, conn:
            cursor = conn.execute(
                "INSERT INTO scenes (saved_at, filename, image_png, result_json) VALUES (?, ?, ?, ?)",
                (saved_at, scene["filename"], scene["image_png"],
                 json.dumps(scene["result"], ensure_ascii=False, allow_nan=False)),
            )
            return cursor.lastrowid

    def choices(self):
        with closing(self.connect()) as conn:
            rows = conn.execute("SELECT id, saved_at, filename FROM scenes ORDER BY id DESC")
            return [
                (f'{row["id"]} · {row["saved_at"][:19].replace("T", " ")} · {row["filename"]}', str(row["id"]))
                for row in rows
            ]

    def get(self, scene_id):
        with closing(self.connect()) as conn:
            row = conn.execute("SELECT * FROM scenes WHERE id = ?", (scene_id,)).fetchone()
        if row is None:
            return None
        return bytes(row["image_png"]), self.record(row)

    def recent(self, *, limit, offset=0):
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM scenes ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)
            )
            for row in rows:
                yield row["image_png"], self.record(row)

    @staticmethod
    def record(row):
        return {
            "id": row["id"],
            "saved_at": row["saved_at"],
            "filename": row["filename"],
            **json.loads(row["result_json"]),
        }

    def export(self, scene_id=None):
        with closing(self.connect()) as conn:
            if scene_id is None:
                rows = conn.execute(
                    "SELECT id, saved_at, filename, result_json FROM scenes ORDER BY id DESC"
                )
                document = [self.record(row) for row in rows]
            else:
                row = conn.execute(
                    "SELECT id, saved_at, filename, result_json FROM scenes WHERE id = ?", (scene_id,)
                ).fetchone()
                if row is None:
                    return None
                document = self.record(row)
        export_dir = self.data_dir / "exports"
        export_dir.mkdir(exist_ok=True)
        name = f"scene_{scene_id}" if scene_id is not None else "history"
        path = export_dir / f"{name}_{uuid4().hex[:8]}.json"
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        return str(path)
