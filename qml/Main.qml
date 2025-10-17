import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Controls.Material
import QtQuick.Dialogs
import QtQuick.Window

ApplicationWindow {
    id: window
    width: 1100
    height: 720
    visible: true
    title: "HF Chat Template Finder"
    Material.theme: Material.System

    property string currentTemplateModelId: ""
    property string currentTemplateText: ""
    property string pendingDownloadModelId: ""
    property string pendingCopyModelId: ""
    property string selectedFormat: "txt" // txt, jinja, json, yaml, md
    property bool filterHasTemplateOnly: false
    property var filterMap: ({
        'txt': 'Text (*.txt)',
        'jinja': 'Jinja (*.jinja)',
        'json': 'JSON (*.json)',
        'yaml': 'YAML (*.yaml *.yml)',
        'md': 'Markdown (*.md)'
    })

    header: ToolBar {
        RowLayout {
            anchors.fill: parent
            spacing: 12

            ToolButton {
                text: "⟲"
                font.pixelSize: 20
                ToolTip.visible: hovered
                ToolTip.text: "Focus search"
            }

            TextField {
                id: searchField
                Layout.fillWidth: true
                placeholderText: "Search Hugging Face models (e.g., llama, mistral, qwen)"
                onAccepted: appController.search(text)
                leftInset: 10; rightInset: 10

                Menu {
                    id: searchContext
                    Action { text: "Cut"; onTriggered: searchField.cut() }
                    Action { text: "Copy"; onTriggered: searchField.copy() }
                    Action { text: "Paste"; onTriggered: searchField.paste() }
                    Action { text: "Select All"; onTriggered: searchField.selectAll() }
                    Action { text: "Clear"; onTriggered: searchField.clear() }
                }
                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.RightButton
                    propagateComposedEvents: true
                    onPressed: (mouse)=> {
                        if (mouse.button === Qt.RightButton) {
                            searchContext.popup(mouse.x + searchField.x, mouse.y + searchField.y)
                            mouse.accepted = true
                        }
                    }
                    onReleased: (mouse)=> { mouse.accepted = false }
                }
            }

            ToolButton {
                text: "Search"
                onClicked: appController.search(searchField.text)
            }

            ToolSeparator {}

            MenuBarItem {
                text: "Settings"
                menu: Menu {
                    Action {
                        text: "Set HF Token"
                        onTriggered: tokenDialog.open()
                    }
                }
            }
        }
    }

    footer: ToolBar {
        Label {
            id: statusLabel
            text: statusText
            elide: Text.ElideRight
            anchors.verticalCenter: parent.verticalCenter
            leftPadding: 16
            rightPadding: 16
        }
    }

    property string statusText: "Ready"

    Connections {
        target: appController
        function onSearchStarted() { statusText = "Searching…" }
        function onSearchFinished() { statusText = "Search complete" }
        function onErrorOccurred(msg) { snackbar.show(msg) }
        function onInfoMessage(msg) { snackbar.show(msg) }
        function onTemplatePreviewReady(modelId, tpl) {
            currentTemplateModelId = modelId
            currentTemplateText = tpl
            if (pendingDownloadModelId === modelId) {
                pendingDownloadModelId = ""
                fileDialog.open()
                snackbar.show("Choose where to save…")
            } else if (pendingCopyModelId === modelId) {
                pendingCopyModelId = ""
                appController.copyText(currentTemplateText)
                snackbar.show("Copied to clipboard")
            } else {
                templateDialog.open()
            }
        }
    }

    // Main content
    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // Filters area (future)
        Frame {
            Layout.fillWidth: true
            padding: 8
            RowLayout {
                spacing: 8
                Label { text: "Format:"; color: "#80868b" }
                ComboBox {
                    id: formatBox
                    model: ["txt", "jinja", "json", "yaml", "md"]
                    onCurrentTextChanged: selectedFormat = currentText
                    currentIndex: 0
                }
                CheckBox {
                    id: hasTemplateBox
                    text: "Has template only"
                    checked: filterHasTemplateOnly
                    onToggled: filterHasTemplateOnly = checked
                }
                Item { Layout.fillWidth: true }
            }
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true

            ListView {
                id: listView
                anchors.fill: parent
                clip: true
                model: resultModel
                spacing: 10
                delegate: ItemDelegate {
                    // Roles available: modelId, name, author, likes, downloads, lastModified, hasTemplate, templatePreview, templateName
                    visible: filterHasTemplateOnly ? hasTemplate : true
                    height: visible ? implicitHeight : 0
                    width: listView.width
                    contentItem: ColumnLayout {
                        spacing: 6
                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: name; font.bold: true; font.pointSize: 12 }
                            Label { text: "by " + author; color: "#80868b"; Layout.fillWidth: true }
                            Rectangle {
                                radius: 12
                                color: hasTemplate ? "#e8f5e9" : "#fbe9e7"
                                border.color: hasTemplate ? "#66bb6a" : "#ff8a65"
                                height: 24
                                width: 180
                                Row { anchors.centerIn: parent; spacing: 4
                                    Label { text: hasTemplate ? ((templateName && templateName.length) ? templateName : "Has template") : "Unknown"; color: hasTemplate ? "#2e7d32" : "#e65100" }
                                }
                            }
                        }
                        RowLayout {
                            spacing: 16
                            Label { text: "❤ " + likes; color: "#e91e63" }
                            Label { text: "⬇ " + downloads; color: "#1e88e5" }
                            Label { text: lastModified ? ("Updated " + lastModified) : ""; color: "#80868b"; Layout.fillWidth: true }
                            Button {
                                text: "Preview"
                                onClicked: {
                                    currentTemplateModelId = modelId
                                    appController.previewTemplate(modelId)
                                }
                            }
                            Button {
                                text: "Copy"
                                onClicked: {
                                    if (currentTemplateModelId !== modelId) {
                                        appController.previewTemplate(modelId)
                                        return
                                    }
                                    appController.copyText(currentTemplateText)
                                }
                            }
                            Button {
                                text: "Download"
                                onClicked: {
                                    // Suggest a default filename based on model id and selected format
                                    var ext = (function(fmt){
                                        switch(fmt){
                                        case 'jinja': return '.jinja';
                                        case 'json': return '.json';
                                        case 'yaml': return '.yaml';
                                        case 'md': return '.md';
                                        default: return '.txt';
                                        }
                                    })(selectedFormat)
                                    var safeId = (modelId || 'chat_template').replace(/[^A-Za-z0-9._-]+/g, '_')
                                    var suggested = appController.defaultSavePath(safeId + '_chat_template' + ext)
                                    fileDialog.currentFile = suggested
                                    // Pre-select name filter matching the format
                                    // No need to set selectedNameFilter (read-only in Qt6); nameFilters below are ordered so the desired format is first

                                    if (!templatePreview || templatePreview.length === 0) {
                                        pendingDownloadModelId = modelId
                                        appController.previewTemplate(modelId)
                                        snackbar.show("Fetching template, then choose where to save…")
                                    } else {
                                        currentTemplateModelId = modelId
                                        currentTemplateText = templatePreview
                                        fileDialog.open()
                                        snackbar.show("Choose where to save…")
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    Dialog {
        id: templateDialog
        title: "Chat Template"
        modal: true
        standardButtons: Dialog.Close
        width: Math.min(window.width * 0.8, 900)
        height: Math.min(window.height * 0.7, 600)
        contentItem: ScrollView {
            TextArea {
                id: templateArea
                text: currentTemplateText
                readOnly: true
                wrapMode: TextArea.WrapAnywhere
                font.family: "SF Mono, Menlo, monospace"
                font.pointSize: 11
            }
        }
    }

    Dialog {
        id: tokenDialog
        title: "Set Hugging Face Token"
        modal: true
        standardButtons: Dialog.Ok | Dialog.Cancel
        width: 480
        contentItem: ColumnLayout {
            spacing: 10
            Label { text: "Paste your HF token (optional):" }
            TextField { id: tokenField; echoMode: TextInput.Password; placeholderText: "hf_..." }
        }
        onAccepted: appController.setToken(tokenField.text)
    }

    FileDialog {
        id: fileDialog
        title: "Save chat template"
        fileMode: FileDialog.SaveFile
        defaultSuffix: selectedFormat === 'jinja' ? 'jinja' : (selectedFormat === 'json' ? 'json' : (selectedFormat === 'yaml' ? 'yaml' : (selectedFormat === 'md' ? 'md' : 'txt')))
        nameFilters: {
            // Put the selected format first so it becomes the active filter
            var all = [
                filterMap['txt'],
                filterMap['jinja'],
                filterMap['json'],
                filterMap['yaml'],
                filterMap['md'],
                'All files (*)'
            ]
                // Note: selectedNameFilter is read-only in Qt6's FileDialog.
                // We rely on defaultSuffix and the suggested filename extension instead.
                var out = [filterMap[selectedFormat] || filterMap['txt']]
                for (var i = 0; i < all.length; i++) {
                    if (all[i] !== out[0])
                        out.push(all[i])
                }
                return out
        }
        onAccepted: {
            var p = ""
            if (fileDialog.selectedFile && fileDialog.selectedFile.length) {
                p = fileDialog.selectedFile
            } else if (fileDialog.fileUrl) {
                p = fileDialog.fileUrl
            } else if (fileDialog.currentFile) {
                p = fileDialog.currentFile
            }
            appController.saveTemplateAs(currentTemplateModelId, selectedFormat, p)
        }
    }

    // Minimal custom snackbar/Toast
    Popup {
        id: snackbar
        x: (window.width - width) / 2
        y: window.height - height - 24
        padding: 12
        modal: false
        focus: false
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        background: Rectangle {
            radius: 6
            color: "#323232"
            opacity: 0.95
        }
        contentItem: Label {
            id: snackbarLabel
            color: "white"
            text: ""
            wrapMode: Text.WordWrap
        }
        function show(message) {
            snackbarLabel.text = message
            snackbar.open()
            timer.restart()
        }
        Timer {
            id: timer
            interval: 2500
            repeat: false
            onTriggered: snackbar.close()
        }
    }
}
