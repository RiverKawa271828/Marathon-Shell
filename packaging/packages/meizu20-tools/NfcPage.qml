// SPDX-License-Identifier: GPL-3.0-or-later
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "Style.js" as Style

Flickable {
    id: page
    readonly property string pageTitle: qsTr("NFC reader")
    readonly property var card: nfcctl.card
    readonly property bool detected: !!card.type
    readonly property bool foreground: visible && Qt.application.state === Qt.ApplicationActive
    onForegroundChanged: nfcctl.observe(foreground)
    Component.onCompleted: nfcctl.observe(foreground)
    Component.onDestruction: nfcctl.observe(false)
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
            Layout.fillWidth: true
            color: nfcctl.failed ? Style.warning : Style.textSecondary
            wrapMode: Text.Wrap
            text: nfcctl.failed ? qsTr("NFC monitoring unavailable. Check NFC in Settings and reopen this page.")
                : qsTr("Enable NFC in Settings and hold the tag near the upper back of the phone. If Android is using NFC, release it there first.")
        }
        Label {
            visible: page.detected
            text: qsTr("Last detected card")
            color: Style.accent
            font.pixelSize: Style.fontTitle
        }
        Label {
            visible: page.detected
            Layout.fillWidth: true
            padding: Style.margin
            color: Style.textPrimary
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            text: (page.card.type ?? "") + (page.card.atqa ? "\nATQA  " + page.card.atqa + "     SAK  " + page.card.sak : "")
                + (page.card.uid ? "\nUID  " + page.card.uid : "")
            background: Rectangle { color: Style.cardBg; radius: Style.radius }
        }
        Button {
            visible: !!page.card.uid
            Layout.minimumHeight: 48
            text: qsTr("Copy UID")
            onClicked: nfcctl.copyUid()
        }
        Label {
            visible: page.detected
            text: qsTr("NDEF records")
            color: Style.accent
            font.pixelSize: Style.fontTitle
        }
        Label {
            visible: page.detected && nfcctl.records.length === 0
            Layout.fillWidth: true
            color: Style.textSecondary
            wrapMode: Text.Wrap
            text: page.card.classic ? qsTr("Classic sectors require authentication. Remove the card and toggle NFC in Settings before scanning another card.")
                : qsTr("No readable records. The tag may be empty, protected or unsupported.")
        }
        Repeater {
            model: nfcctl.records
            Label {
                required property string modelData
                Layout.fillWidth: true
                padding: Style.margin
                text: modelData
                textFormat: Text.PlainText
                color: Style.textPrimary
                wrapMode: Text.Wrap
                background: Rectangle { color: Style.cardBg; radius: Style.radius }
            }
        }
    }
}
