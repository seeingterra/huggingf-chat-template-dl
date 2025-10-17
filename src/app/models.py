from PySide6.QtCore import Qt, QAbstractListModel, QModelIndex


class ResultItem:
    __slots__ = (
        "modelId",
        "name",
        "author",
        "likes",
        "downloads",
        "lastModified",
        "hasTemplate",
        "templateName",
        "templatePreview",
    )

    def __init__(self, **kw):
        self.modelId = kw.get("modelId", "")
        self.name = kw.get("name", "")
        self.author = kw.get("author", "")
        self.likes = kw.get("likes", 0)
        self.downloads = kw.get("downloads", 0)
        self.lastModified = kw.get("lastModified", "")
        self.hasTemplate = kw.get("hasTemplate", False)
        self.templateName = kw.get("templateName", "Unknown")
        self.templatePreview = kw.get("templatePreview", None)


class ModelListModel(QAbstractListModel):
    ModelIdRole = Qt.UserRole + 1
    NameRole = Qt.UserRole + 2
    AuthorRole = Qt.UserRole + 3
    LikesRole = Qt.UserRole + 4
    DownloadsRole = Qt.UserRole + 5
    LastModifiedRole = Qt.UserRole + 6
    HasTemplateRole = Qt.UserRole + 7
    TemplatePreviewRole = Qt.UserRole + 8
    TemplateNameRole = Qt.UserRole + 9

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []
        self._template_cache = {}  # modelId -> template string

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._items)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        item = self._items[index.row()]
        if role == self.ModelIdRole:
            return item.modelId
        if role == self.NameRole:
            return item.name
        if role == self.AuthorRole:
            return item.author
        if role == self.LikesRole:
            return item.likes
        if role == self.DownloadsRole:
            return item.downloads
        if role == self.LastModifiedRole:
            return item.lastModified
        if role == self.HasTemplateRole:
            return item.hasTemplate
        if role == self.TemplatePreviewRole:
            return item.templatePreview
        if role == self.TemplateNameRole:
            return item.templateName
        return None

    def roleNames(self):
        return {
            self.ModelIdRole: b"modelId",
            self.NameRole: b"name",
            self.AuthorRole: b"author",
            self.LikesRole: b"likes",
            self.DownloadsRole: b"downloads",
            self.LastModifiedRole: b"lastModified",
            self.HasTemplateRole: b"hasTemplate",
            self.TemplatePreviewRole: b"templatePreview",
            self.TemplateNameRole: b"templateName",
        }

    def resetFromResults(self, results):
        self.beginResetModel()
        self._items = [ResultItem(**r) for r in results]
        self.endResetModel()

    def setTemplateForModel(self, model_id: str, template: str):
        self._template_cache[model_id] = template
        # Update the first matching item
        for row, item in enumerate(self._items):
            if item.modelId == model_id:
                item.templatePreview = template
                # Attempt to infer a template name from the content
                item.templateName = self._infer_name(template) or "Detected"
                self.dataChanged.emit(self.index(row), self.index(row), [self.TemplatePreviewRole, self.TemplateNameRole])
                break

    def templateForModel(self, model_id: str):
        return self._template_cache.get(model_id)

    def _infer_name(self, tpl: str) -> str:
        t = (tpl or "").lower()
        # Common names
        if "llama" in t or "alpaca" in t or "[inst]" in t:
            return "LLaMA/Alpaca"
        if "<|system|>" in tpl and "<|assistant|>" in tpl:
            return "OpenAI-ChatML"
        if "mistral" in t:
            return "Mistral"
        if "qwen" in t:
            return "Qwen"
        if "vicuna" in t:
            return "Vicuna"
        if "zephyr" in t:
            return "Zephyr"
        return ""
