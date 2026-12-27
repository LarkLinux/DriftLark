import QtQuick

Rectangle {
    id: root
    property int stage
    color: "#030714"

    Image {
        anchors.fill: parent
        source: "file:///usr/share/wallpapers/Driftlark/contents/images/1672x941.png"
        fillMode: Image.PreserveAspectCrop
        opacity: 0.22
    }
    Image {
        id: bird
        anchors.centerIn: parent
        width: Math.min(parent.width, parent.height) * 0.16
        height: width
        source: "file:///usr/share/pixmaps/driftlark.png"
        mipmap: true
        opacity: 0
        NumberAnimation on opacity {
            from: 0
            to: 1
            duration: 450
            easing.type: Easing.OutQuad
        }
    }
    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: bird.bottom
        anchors.topMargin: bird.height * 0.26
        spacing: 8
        Repeater {
            model: 3
            Rectangle {
                required property int index
                width: 6
                height: 6
                radius: 3
                color: "#62eaff"
                opacity: 0.25
                SequentialAnimation on opacity {
                    running: root.visible && root.stage < 5
                    loops: Animation.Infinite
                    PauseAnimation { duration: index * 150 }
                    NumberAnimation { to: 1; duration: 300 }
                    NumberAnimation { to: 0.25; duration: 450 }
                    PauseAnimation { duration: 600 - index * 150 }
                }
            }
        }
    }
}
