import asyncio
import os
import re
import runpy
import secrets
import socket
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

PORT = 8000
URL = "http://127.0.0.1:8000"
TITLE = "Dota Coach"
GAME = Path("steamapps/common/dota 2 beta")
BINARY = Path("game/bin/win64/dota2.exe")
CFG = Path("game/dota/cfg/gamestate_integration/gamestate_integration_coach.cfg")
DATA = Path(os.getenv("LOCALAPPDATA", ".")) / "DotaCoach"


def find_game(steam):
    index = steam / "steamapps/libraryfolders.vdf"
    libraries = [steam]
    if index.exists():
        paths = re.findall(
            r'"path"\s*"([^"]+)"',
            index.read_text(encoding="utf-8-sig", errors="replace"),
        )
        libraries.extend(Path(p.replace("\\\\", "\\")) for p in paths)
    return next(
        (
            library / GAME
            for library in libraries
            if (library / GAME / BINARY).is_file()
        ),
        None,
    )


def configure(root, folder):
    if not (root / BINARY).is_file():
        raise ValueError("Выберите dota2.exe из папки game\\bin\\win64.")
    token_file = folder / "token"
    if not token_file.exists():
        with token_file.open("x", encoding="ascii") as f:
            f.write(secrets.token_hex(32))
    token = token_file.read_text(encoding="ascii")
    if not re.fullmatch("[a-f0-9]{64}", token):
        raise ValueError("Повреждён локальный ключ Dota Coach.")
    path = root / CFG
    template = Path(__file__).with_name(CFG.name + ".example")
    if not template.exists():
        template = template.parent.parent / template.name
    text = template.read_text(encoding="utf-8").replace("REPLACE_LOCALLY", token)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes().replace(b"\r\n", b"\n") != text.encode():
            raise ValueError(
                f"Уже есть другой конфиг. Сохраните его под другим именем и повторите.\n{path}"
            )
    else:
        with path.open("x", encoding="utf-8") as f:
            f.write(text)
    (folder / "game.txt").write_text(str(root), encoding="utf-8")
    return token


def choose_game(hwnd):
    import winreg

    import win32gui as gui

    saved = DATA / "game.txt"
    root = Path(saved.read_text(encoding="utf-8")) if saved.exists() else None
    if not root or not (root / BINARY).is_file():
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"
            ) as key:
                root = find_game(Path(winreg.QueryValueEx(key, "SteamPath")[0]))
        except OSError:
            root = None
    if not root:
        try:
            filename, _, _ = gui.GetOpenFileNameW(
                hwndOwner=hwnd,
                Title="Укажите game\\bin\\win64\\dota2.exe",
                Filter="Dota 2\0dota2.exe\0\0",
                Flags=0x1808,
            )
        except gui.error as exc:
            if exc.winerror == 0:
                return None
            raise
        file = Path(filename)
        if len(file.parents) < 4 or file.name.lower() != "dota2.exe":
            raise ValueError("Выберите dota2.exe.")
        root = file.parents[3]
    if (
        gui.MessageBox(
            hwnd,
            f"Подключить Dota 2?\n{root}\n\nБудет проверен или создан файл {CFG.name}.",
            TITLE,
            0x24,
        )
        != 6
    ):
        return None
    return configure(root, DATA)


def start(token):
    # Reserve the port before the setup dialog can write a GSI config.
    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", PORT))
        except OSError as exc:
            raise RuntimeError(
                "Порт 8000 занят или недоступен. Освободите его и повторите запуск."
            ) from exc
        if callable(token):
            token = token()
        if token is None:
            return None
        # Uvicorn owns the duplicate for the lifetime of this launch.
        return launch(token, listener.dup())


def launch(token, listener):
    os.environ["GSI_TOKEN"] = token
    os.environ["COACH_DB"] = str(DATA / "coach.db")
    import uvicorn

    # Each MCP session manager can be started only once.
    application = runpy.run_module("app")["app"]

    server = uvicorn.Server(
        uvicorn.Config(
            application,
            host="127.0.0.1",
            port=PORT,
            access_log=False,
            log_config=None,
            proxy_headers=False,
        )
    )

    def serve():
        with listener:
            server.run(sockets=[listener])

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    for _ in range(300):
        if server.started:
            return server, thread
        if not thread.is_alive():
            break
        time.sleep(0.05)
    server.should_exit = True
    raise RuntimeError(
        "Сервер не запустился. Закройте другие копии Dota Coach и проверьте порт 8000."
    )


def window():
    import win32api
    import win32con as c
    import win32gui as g

    running = []

    def command(hwnd, msg, w, l):
        if msg == c.WM_DESTROY:
            g.PostQuitMessage(0)
            return 0
        if msg != c.WM_COMMAND:
            return g.DefWindowProc(hwnd, msg, w, l)
        try:
            if w == 3:
                g.DestroyWindow(hwnd)
                return 0
            if not running:
                live = w == 1
                result = start((lambda: choose_game(hwnd)) if live else "")
                if result is None:
                    return 0
                running.extend(result)
                g.EnableWindow(buttons[2 - w], False)
                g.SetWindowText(buttons[w - 1], "Открыть панель")
                g.SetWindowText(
                    status,
                    "Игра подключается через GSI. Оставьте окно открытым."
                    if live
                    else "Демо запущено. Для смены режима перезапустите программу.",
                )
                if live:
                    g.MessageBox(
                        hwnd,
                        "В Steam откройте свойства Dota 2 и добавьте в параметры запуска -gamestateintegration. Сохраните остальные параметры. Перезапустите игру и войдите в тренировочное лобби.",
                        TITLE,
                        64,
                    )
            webbrowser.open(URL)
        except Exception as e:  # noqa: BLE001 - keep errors inside the Win32 callback
            traceback.print_exc()
            g.SetWindowText(status, "Повторите попытку или перезапустите программу.")
            g.MessageBox(hwnd, str(e), TITLE, 16)
        return 0

    wc = g.WNDCLASS()
    wc.hInstance = win32api.GetModuleHandle(None)
    wc.lpszClassName = "FarmwatchLauncher"
    wc.lpfnWndProc = command
    wc.hCursor = g.LoadCursor(0, c.IDC_ARROW)
    wc.hbrBackground = c.COLOR_BTNFACE + 1
    g.RegisterClass(wc)
    hwnd = g.CreateWindow(
        wc.lpszClassName,
        TITLE,
        c.WS_CAPTION | c.WS_SYSMENU | c.WS_MINIMIZEBOX,
        c.CW_USEDEFAULT,
        c.CW_USEDEFAULT,
        510,
        244,
        0,
        0,
        wc.hInstance,
        None,
    )

    def control(cls, text, x, y, width, height, index):
        h = g.CreateWindow(
            cls,
            text,
            c.WS_CHILD | c.WS_VISIBLE,
            x,
            y,
            width,
            height,
            hwnd,
            index,
            wc.hInstance,
            None,
        )
        g.SendMessage(h, c.WM_SETFONT, g.GetStockObject(17), 1)
        return h

    control("STATIC", "FARMWATCH    /    DOTA 2 COACH", 22, 20, 440, 24, 0)
    status = control(
        "STATIC",
        "Выберите режим. Закрытие этого окна остановит сервер.",
        22,
        50,
        450,
        40,
        0,
    )
    buttons = [
        control("BUTTON", "Подключить Dota 2", 22, 95, 218, 42, 1),
        control("BUTTON", "Демо без игры", 252, 95, 218, 42, 2),
    ]
    control("STATIC", "MCP    " + URL + "/mcp", 22, 161, 300, 24, 0)
    control("BUTTON", "Выйти", 360, 151, 110, 32, 3)
    g.ShowWindow(hwnd, c.SW_SHOW)
    g.PumpMessages()
    if running:
        running[0].should_exit = True
        running[1].join(5)


async def smoke():
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    server, thread = start("")
    try:
        async with httpx.AsyncClient(trust_env=False) as client:
            assert (await client.get(URL)).status_code == 200
        async with (
            streamable_http_client(URL + "/mcp") as (r, w, _),
            ClientSession(r, w) as session,
        ):
            await session.initialize()
            result = await session.call_tool("analyze_match", {})
            assert result.structuredContent["current"]["deficit"] == 33
        print("OK: dashboard and MCP")
    finally:
        server.should_exit = True
        thread.join(5)


if __name__ == "__main__":
    DATA.mkdir(parents=True, exist_ok=True)
    with (DATA / "startup.log").open("w", encoding="utf-8", buffering=1) as log:
        sys.stdout = sys.stderr = log
        try:
            if "--smoke-test" in sys.argv:
                asyncio.run(smoke())
            else:
                window()
        except Exception:  # noqa: BLE001 - pythonw has no console for tracebacks
            traceback.print_exc()
            sys.exit(1)
