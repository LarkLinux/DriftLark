import QtQuick
import QtQuick.Window
import org.kde.kirigami as Kirigami

Window {
    id: preview
    flags: Qt.BypassWindowManagerHint | Qt.FramelessWindowHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
    color: "transparent"
    x: outline.unifiedGeometry.x
    y: outline.unifiedGeometry.y
    width: outline.unifiedGeometry.width
    height: outline.unifiedGeometry.height
    visible: outline.active
    readonly property int speed: Math.min(175, Kirigami.Units.longDuration)
    LoggingCategory { id: snapLog; name: "driftlark.snap"; defaultLogLevel: LoggingCategory.Warning }
    onVisibleChanged: if (visible) {
        console.debug(snapLog, "target", outline.geometry, "inset", zone.width, zone.height)
        entrance.restart()
    }
    Rectangle {
        id: zone
        x: outline.geometry.x - preview.x + 5
        y: outline.geometry.y - preview.y + 5
        width: Math.max(0,outline.geometry.width-10)
        height: Math.max(0,outline.geometry.height-10)
        radius: 18
        border.width: 2
        border.color: "#b579eaff"
        gradient: Gradient {
            GradientStop { position: 0; color: "#5939c6ef" }
            GradientStop { position: 1; color: "#49304da8" }
        }
        Rectangle {
            anchors.fill: parent
            anchors.margins: 3
            radius: 15
            color: "transparent"
            border.color: "#36ffffff"
        }
        ParallelAnimation {
            id: entrance
            NumberAnimation { target: zone; property: "opacity"; from: 0; to: 1; duration: preview.speed }
            NumberAnimation { target: zone; property: "scale"; from: 0.965; to: 1; duration: preview.speed; easing.type: Easing.OutCubic }
        }
    }
}
