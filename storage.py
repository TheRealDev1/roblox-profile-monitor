"""Leitura e gravação do estado em JSON."""

import json
import os
import tempfile
from pathlib import Path

SCHEMA_VERSION = 1


class StorageError(Exception):
    pass


def empty_state() -> dict:
    return {
        "version": SCHEMA_VERSION,
        "user_id": None,
        "configured_username": None,
        "username": None,
        "avatar_url": None,
        "display_name": None,
        "friends": None,
        "followers": None,
        "following": None,
        "last_check": None,
        "status_pending": False,
        "history": [],
    }


def load_state(path: Path) -> dict:
    """Arquivo inexistente vira estado vazio; arquivo corrompido é erro.

    Recomeçar do zero em silêncio apagaria o histórico.
    """
    path = Path(path)
    if not path.exists():
        return empty_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise StorageError(f"Não foi possível ler {path.name}: {exc}") from None
    if not isinstance(data, dict) or not isinstance(data.get("history", []), list):
        raise StorageError(f"Formato inesperado em {path.name}")
    return {**empty_state(), **data}


def save_state(path: Path, state: dict) -> None:
    """Gravação atômica: uma interrupção não deixa o arquivo pela metade."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
            json.dump(state, file, ensure_ascii=False, indent=2)
            file.write("\n")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)
