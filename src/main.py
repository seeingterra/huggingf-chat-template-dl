import os
import sys
from pathlib import Path
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtCore import QUrl

from app.controller import AppController


def main():
    app = QGuiApplication(sys.argv)
    # Optional: Set a modern default font on macOS
    if sys.platform == "darwin":
        app.setFont(app.font())

    engine = QQmlApplicationEngine()
    controller = AppController()

    # Expose controller and model
    engine.rootContext().setContextProperty("appController", controller)
    engine.rootContext().setContextProperty("resultModel", controller.model)

    base_dir = Path(__file__).resolve().parent
    qml_path = (base_dir.parent / "qml" / "Main.qml").resolve()
    engine.load(QUrl.fromLocalFile(str(qml_path)))

    if not engine.rootObjects():
        return -1

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
