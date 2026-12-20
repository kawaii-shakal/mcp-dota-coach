import pytest

from windows.desktop import BINARY, CFG, GAME, configure, find_game


def test_steam_and_config(tmp_path):
    steam = tmp_path / "Steam"
    library = tmp_path / "Игры Steam"
    index = steam / "steamapps/libraryfolders.vdf"
    index.parent.mkdir(parents=True)
    index.write_text(f'"path" "{library.as_posix()}"', encoding="utf-8")
    root = library / GAME
    assert find_game(steam) is None
    with pytest.raises(ValueError):
        configure(root, tmp_path)
    (root / BINARY).parent.mkdir(parents=True)
    (root / BINARY).touch()
    assert find_game(steam) == root
    token = configure(root, tmp_path)
    assert token == configure(root, tmp_path)
    config = root / CFG
    assert token in config.read_text()
    config.write_text("existing")
    with pytest.raises(ValueError):
        configure(root, tmp_path)
    assert config.read_text() == "existing"
