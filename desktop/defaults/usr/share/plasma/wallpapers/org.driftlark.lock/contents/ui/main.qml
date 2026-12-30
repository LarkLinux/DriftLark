import QtQuick
import org.kde.plasma.plasmoid 2.0
import "../../../../../driftlark/access" as Glass

WallpaperItem {
    Glass.SessionMotion { id: motion }
    Rectangle {
        anchors.fill: parent
        color: "#07132b"
        Image {
            anchors.fill: parent
            source: "../../../../../wallpapers/Driftlark/contents/images/1672x941.png"
            fillMode: Image.PreserveAspectCrop
            opacity: status === Image.Ready ? 0.93 : 0
            Behavior on opacity { NumberAnimation { duration: motion.ms(380); easing.type: Easing.OutCubic } }
        }
        Glass.LockFace {
            anchors.fill: parent
        }
    }
}
