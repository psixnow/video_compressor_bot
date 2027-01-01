from pathlib import Path


def human_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if size < 1024 or unit == "ГБ":
            return f"{size:.1f} {unit}".replace(".0 ", " ")
        size /= 1024
    return f"{num_bytes} Б"


def make_tmp_dir(base: str, user_id: int, file_id: str) -> Path:
    d = Path(base) / str(user_id) / file_id
    d.mkdir(parents=True, exist_ok=True)
    return d