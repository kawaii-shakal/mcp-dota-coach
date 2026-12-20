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


def test_retry_port_and_restart(tmp_path, monkeypatch):
    import socket

    from windows import desktop

    monkeypatch.setattr(desktop, "DATA", tmp_path)
    monkeypatch.setenv("GSI_TOKEN", "")
    monkeypatch.setenv("COACH_DB", str(tmp_path / "coach.db"))
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        port = busy.getsockname()[1]
        monkeypatch.setattr(desktop, "PORT", port)
        busy.listen()
        with pytest.raises(RuntimeError):
            desktop.start(lambda: pytest.fail("Setup must wait for a free port"))
    for key in ("", "test" * 8):
        server, thread = desktop.start(key)
        server.should_exit = True
        thread.join(5)
        assert not thread.is_alive()
