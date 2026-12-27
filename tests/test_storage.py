import pytest

from storage import StorageError, empty_state, load_state, save_state


def test_grava_e_le_json(tmp_path):
    path = tmp_path / "sub" / "state.json"
    state = {**empty_state(), "display_name": "João ✓", "history": [{"id": "a"}]}
    save_state(path, state)
    assert load_state(path) == state
    assert list(path.parent.iterdir()) == [path]  # sem temporários


def test_arquivo_inexistente(tmp_path):
    assert load_state(tmp_path / "nada.json") == empty_state()


def test_arquivo_corrompido_nao_e_sobrescrito(tmp_path):
    path = tmp_path / "state.json"
    path.write_text("{quebrado", encoding="utf-8")
    with pytest.raises(StorageError):
        load_state(path)
    assert path.read_text(encoding="utf-8") == "{quebrado"
