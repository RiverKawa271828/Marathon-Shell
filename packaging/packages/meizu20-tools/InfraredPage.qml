// SPDX-License-Identifier: GPL-3.0-or-later
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "Style.js" as Style

Flickable {
    id: page
    readonly property string pageTitle: qsTr("Infrared")
    readonly property string code: infrared.preview(input.text)
    property bool showStatus: false
    readonly property bool foreground: visible && Qt.application.state === Qt.ApplicationActive
    onForegroundChanged: if (!foreground) infrared.stop()
    Component.onDestruction: infrared.stop()
    contentWidth: width
    contentHeight: column.implicitHeight + 2 * Style.margin
    clip: true

    ColumnLayout {
        id: column
        x: Style.margin
        y: Style.margin
        width: parent.width - 2 * Style.margin
        spacing: Style.gap

        Label {
            text: qsTr("Morse message")
            color: Style.textPrimary
            font.pixelSize: Style.fontTitle
        }
        TextField {
            id: input
            Layout.fillWidth: true
            Layout.minimumHeight: 48
            text: "SOS"
            maximumLength: 64
            readOnly: infrared.sending
            Accessible.name: qsTr("Morse message")
            color: Style.textPrimary
            background: Rectangle {
                radius: Style.radius
                color: Style.cardBg
                border.color: input.activeFocus ? Style.accent : Style.border
            }
            onTextEdited: page.showStatus = false
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: Style.textSecondary
            text: qsTr("Use letters and numbers, or dots and dashes. Separate Morse letters with spaces and words with /.")
        }
        Label {
            Layout.fillWidth: true
            padding: Style.margin
            textFormat: Text.PlainText
            text: page.code || qsTr("Enter a valid message")
            font.family: "monospace"
            font.pixelSize: 21
            wrapMode: Text.Wrap
            color: page.code ? Style.accent : Style.warning
            background: Rectangle { color: Style.cardBg; radius: Style.radius }
        }
        Label {
            color: Style.textSecondary
            text: qsTr("38 kHz  ·  Dot 0.1 s  ·  Dash 0.3 s")
        }
        ProgressBar {
            Layout.fillWidth: true
            visible: infrared.sending
            value: infrared.progress / 100
        }
        Button {
            Layout.fillWidth: true
            Layout.minimumHeight: 48
            enabled: page.foreground && (infrared.sending || page.code.length > 0)
            text: infrared.sending ? qsTr("Stop") : qsTr("Send infrared")
            onClicked: {
                Qt.inputMethod.hide()
                page.showStatus = true
                if (infrared.sending) infrared.stop()
                else infrared.send(input.text)
            }
        }
        Label {
            Layout.fillWidth: true
            visible: page.showStatus
            text: infrared.status
            color: Style.textSecondary
            wrapMode: Text.Wrap
        }
    }
}
