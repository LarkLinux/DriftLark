import QtQuick
import org.kde.kwin.decoration

Decoration {
    id: frame
    readonly property int barHeight: Math.max(36, caption.implicitHeight + 12)
    DecorationOptions {
        id: options
        deco: decoration
    }

    Component.onCompleted: {
        borders.setBorders(1)
        extendedBorders.setBorders(4)
        borders.setTitle(barHeight)
        maximizedBorders.setTitle(barHeight)
        decoration.installTitleItem(title)
    }
    onBarHeightChanged: {
        if (borders && maximizedBorders) {
            borders.setTitle(barHeight)
            maximizedBorders.setTitle(barHeight)
        }
    }

    Rectangle {
        // Paint only the frame. The client owns every pixel inside it.
        anchors.fill: parent
        color: "transparent"
        border.width: decoration.client.maximized ? 0 : 1
        border.color: decoration.client.active ? "#a491d3ec" : "#517089a2"
        Behavior on border.color { ColorAnimation { duration: 125 } }
    }
    Rectangle {
        id: title
        width: parent.width
        height: frame.barHeight
        property color tint: options.titleBarColor
        Behavior on tint { ColorAnimation { duration: 125 } }
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.lighter(title.tint, 1.22) }
            GradientStop { position: 1; color: title.tint }
        }
        Row {
            id: leftGroup
            x: decoration.client.maximized ? 0 : 6
            Repeater {
                model: options.titleButtonsLeft
                GlassButton { buttonType: modelData; height: title.height }
            }
        }
        Text {
            id: caption
            anchors.centerIn: parent
            width: Math.max(0, parent.width - 2 * Math.max(leftGroup.width,rightGroup.width) - 30)
            horizontalAlignment: Text.AlignHCenter
            text: decoration.client.caption
            textFormat: Text.PlainText
            elide: Text.ElideMiddle
            color: options.fontColor
            font: options.titleFont
        }
        Row {
            id: rightGroup
            anchors.right: parent.right
            anchors.rightMargin: decoration.client.maximized ? 0 : 6
            Repeater {
                model: options.titleButtonsRight
                GlassButton { buttonType: modelData; height: title.height }
            }
        }
    }
}
