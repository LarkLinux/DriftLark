import QtQuick
import "../breeze" as Native
import "../../../driftlark/access" as Glass

// Keep the upstream session selector, virtual keyboard and authentication flow.
Native.Main {
    NumberAnimation on opacity {
        from: 0.4; to: 1; duration: 440; easing.type: Easing.OutCubic
    }
    Connections {
        target: sddm
        function onLoginFailed() { retry.restart() }
    }
    SequentialAnimation {
        id: retry
        NumberAnimation { target: loginFace; property: "xOffset"; to: -5; duration: 55 }
        NumberAnimation { target: loginFace; property: "xOffset"; to: 4; duration: 85 }
        NumberAnimation { target: loginFace; property: "xOffset"; to: 0; duration: 80 }
    }
    Glass.LockFace {
        id: loginFace
        property real xOffset: 0
        transform: Translate { x: loginFace.xOffset }
        anchors.fill: parent
        login: true
    }
}
