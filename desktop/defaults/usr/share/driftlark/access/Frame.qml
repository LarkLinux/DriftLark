import QtQuick

Item {
    id: frame
    property bool locked: false
    readonly property bool compact: width < 820 || height < 560
    readonly property string lang: Qt.locale().name.slice(0, 2)

    // Leave the center clear for native prompts and bottom row for actions.
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "#5e040d21" }
            GradientStop { position: 0.32; color: "#00040d21" }
            GradientStop { position: 0.68; color: "#00040d21" }
            GradientStop { position: 1; color: "#5e040d21" }
        }
    }
    Rectangle {
        visible: !frame.compact
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.verticalCenter: parent.verticalCenter
        width: Math.min(490, parent.width * 0.54)
        height: Math.min(690, parent.height - 148)
        radius: 36
        border.width: 1
        border.color: "#40d2ebff"
        gradient: Gradient {
            GradientStop { position: 0; color: frame.locked ? "#c0203556" : "#133f85c1" }
            GradientStop { position: 0.42; color: frame.locked ? "#b70d1b36" : "#080d1b36" }
            GradientStop { position: 1; color: frame.locked ? "#a7152949" : "#153473a2" }
        }
    }
    Rectangle {
        x: 24
        y: 24
        visible: !frame.compact
        width: identity.width + 30
        height: 50
        radius: 25
        color: "#b110203d"
        border.color: "#607eaacc"
        Row {
            id: identity
            anchors.centerIn: parent
            spacing: 10
            Image {
                width: 34
                height: 34
                source: "file:///usr/share/pixmaps/driftlark.png"
                mipmap: true
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: frame.locked ? (frame.lang === "uk" ? "Заблоковано" :
                    frame.lang === "ru" ? "Заблокировано" : "Locked") : "DriftLark"
                font.pixelSize: 16
                font.weight: Font.DemiBold
                color: "#eff6ff"
            }
        }
    }
}
