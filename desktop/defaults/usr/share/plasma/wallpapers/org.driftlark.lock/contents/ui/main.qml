import QtQuick
import org.kde.plasma.plasmoid 2.0
import "../../../../../driftlark/access" as Glass

WallpaperItem {
    Rectangle {
        anchors.fill: parent
        color: "#07132b"
        Image {
            anchors.fill: parent
            source: "file:///usr/share/wallpapers/Driftlark/contents/images/1672x941.png"
            fillMode: Image.PreserveAspectCrop
            opacity: 0.64
        }
        Glass.Frame {
            anchors.fill: parent
            locked: true
        }
    }
}
