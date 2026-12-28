import QtQuick
import org.kde.kwin.decoration

DecorationButton {
    id: control
    width: 30
    readonly property bool closeAction: buttonType === DecorationOptions.DecorationButtonClose
    readonly property bool minimizeAction: buttonType === DecorationOptions.DecorationButtonMinimize
    readonly property bool zoomAction: buttonType === DecorationOptions.DecorationButtonMaximizeRestore
    readonly property bool traffic: closeAction || minimizeAction || zoomAction
    readonly property color tint: closeAction ? "#ff766e" : minimizeAction ? "#ffc657" : "#50dc92"
    readonly property string mark: {
        switch (buttonType) {
        case DecorationOptions.DecorationButtonClose: return "×"
        case DecorationOptions.DecorationButtonMinimize: return "−"
        case DecorationOptions.DecorationButtonMaximizeRestore: return decoration.client.maximized ? "↙" : "↗"
        case DecorationOptions.DecorationButtonQuickHelp: return "?"
        case DecorationOptions.DecorationButtonKeepAbove: return "↑"
        case DecorationOptions.DecorationButtonKeepBelow: return "↓"
        case DecorationOptions.DecorationButtonOnAllDesktops: return "◇"
        case DecorationOptions.DecorationButtonShade: return "⌃"
        case DecorationOptions.DecorationButtonExplicitSpacer: return ""
        default: return "≡"
        }
    }
    Rectangle {
        anchors.centerIn: parent
        visible: control.traffic
        width: 16
        height: 16
        radius: 8
        color: !control.enabled || (!decoration.client.active && !control.hovered)
            ? "#97a6ba" : control.pressed ? Qt.darker(control.tint,1.2) : control.tint
        border.color: "#28101f32"
    }
    Text {
        anchors.centerIn: parent
        text: control.mark
        font.pixelSize: 15
        font.bold: true
        visible: !control.traffic || (control.enabled && control.hovered)
        color: control.traffic ? "#211c25" : options.fontColor
    }
}
