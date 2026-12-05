import sys

from app import start_app


def main():
    if sys.platform != "win32":
        raise SystemExit("Окно рассчитано на Windows. Для просмотра запустите app.py.")
    try:
        import webview
    except ImportError as error:
        raise SystemExit("Установите зависимости окна из requirements-desktop.txt.") from error

    (_, address, _), app = start_app(desktop=True)
    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.create_window("Детектор фруктов", address, width=1180, height=850, min_size=(650, 540))
        webview.start(gui="edgechromium")
    finally:
        app.close()


if __name__ == "__main__":
    main()
