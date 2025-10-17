from PySide6.QtCore import QObject, Signal, Slot, QThreadPool
from .workers import SearchWorker, TemplateFetchWorker
from .models import ModelListModel


class AppController(QObject):
    # Signals emitted to QML
    searchStarted = Signal()
    searchFinished = Signal()
    errorOccurred = Signal(str)
    infoMessage = Signal(str)
    templatePreviewReady = Signal(str, str)  # modelId, template

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread_pool = QThreadPool.globalInstance()
        self.model = ModelListModel()
        self._hf_token = None

    @Slot(str)
    def setToken(self, token: str):
        self._hf_token = token.strip() or None
        self.infoMessage.emit("Token updated")

    @Slot(str)
    def search(self, query: str):
        query = (query or "").strip()
        self.searchStarted.emit()
        worker = SearchWorker(query=query, token=self._hf_token)
        worker.signals.error.connect(self.errorOccurred)
        worker.signals.finished.connect(self.searchFinished)
        worker.signals.resultsReady.connect(self._onResults)
        self._thread_pool.start(worker)

    @Slot(str)
    def previewTemplate(self, model_id: str):
        print(f"[AppController] previewTemplate called for {model_id}")
        worker = TemplateFetchWorker(model_id=model_id, token=self._hf_token)
        worker.signals.error.connect(self.errorOccurred)
        worker.signals.templateReady.connect(self._onTemplateReady)
        self._thread_pool.start(worker)

    @Slot(str, str)
    def saveTemplate(self, model_id: str, path: str):
        try:
            print(f"[AppController] saveTemplate called for {model_id} to {path}")
            from PySide6.QtCore import QUrl
            from pathlib import Path
            tpl = self.model.templateForModel(model_id)
            if tpl is None:
                raise RuntimeError("No template loaded for this model yet. Click preview first.")
            # Convert file URL to local path if needed
            # Delegate to saveTemplateAs with default 'txt'
            return self.saveTemplateAs(model_id, 'txt', path)
        except Exception as e:
            self.errorOccurred.emit(str(e))

    @Slot(str, str, str)
    def saveTemplateAs(self, model_id: str, fmt: str, path):
        try:
            from PySide6.QtCore import QUrl
            from pathlib import Path
            import json as _json
            tpl = self.model.templateForModel(model_id)
            if tpl is None:
                raise RuntimeError("No template loaded for this model yet. Click preview first.")
            # Normalize QUrl or URL-string to filesystem path
            try:
                if isinstance(path, QUrl):
                    path = path.toLocalFile() or path.toString()
                else:
                    path = str(path)
                if path.startswith("file:"):
                    path = QUrl(path).toLocalFile()
            except Exception:
                path = str(path)
            # Format content by fmt
            fmt = (fmt or 'txt').lower()
            content, ext = self._format_template_content(tpl, fmt)
            p = Path(path)
            # Append default extension if none provided
            if not p.suffix:
                p = p.with_suffix(ext)
            if p.parent and not p.parent.exists():
                p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding='utf-8')
            self.infoMessage.emit(f"Saved to {str(p)}")
        except Exception as e:
            self.errorOccurred.emit(str(e))

    def _format_template_content(self, tpl: str, fmt: str):
        fmt = fmt.lower()
        if fmt in ('txt', 'text', 'raw'):
            return tpl, '.txt'
        if fmt in ('jinja', 'j2'):
            return tpl, '.jinja'
        if fmt == 'json':
            import json as _json
            return _json.dumps({'chat_template': tpl}, indent=2, ensure_ascii=False), '.json'
        if fmt in ('yaml', 'yml'):
            # Minimal YAML without requiring pyyaml
            lines = tpl.splitlines()
            block = 'chat_template: |\n' + "\n".join(('  ' + line) for line in lines)
            return block, '.yaml'
        if fmt in ('md', 'markdown'):
            return f"```jinja\n{tpl}\n```\n", '.md'
        # Default
        return tpl, '.txt'

    @Slot(str, result=str)
    def defaultSavePath(self, filename: str) -> str:
        try:
            from pathlib import Path
            home = Path.home()
            downloads = home / 'Downloads'
            base = downloads if downloads.exists() else home
            return str((base / filename))
        except Exception:
            return filename

    @Slot(str)
    def copyTemplate(self, model_id: str):
        # QML side will handle clipboard via Qt.application.clipboard; we emit the template via signal
        print(f"[AppController] copyTemplate called for {model_id}")
        tpl = self.model.templateForModel(model_id)
        if tpl is None:
            self.errorOccurred.emit("No template loaded for this model yet. Click preview first.")
            return
        self.templatePreviewReady.emit(model_id, tpl)

    @Slot(str)
    def copyText(self, text: str):
        try:
            from PySide6.QtGui import QGuiApplication
            QGuiApplication.clipboard().setText(text or "")
            self.infoMessage.emit("Copied to clipboard")
        except Exception as e:
            self.errorOccurred.emit(str(e))

    def _onTemplateReady(self, model_id: str, tpl: str):
        print(f"[AppController] _onTemplateReady for {model_id}, {len(tpl)} bytes")
        self.model.setTemplateForModel(model_id, tpl)
        self.templatePreviewReady.emit(model_id, tpl)

    def _onResults(self, results):
        try:
            print(f"[AppController] results received: {len(results)}")
        except Exception:
            pass
        self.model.resetFromResults(results)
