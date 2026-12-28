import QtQuick

Rectangle {
    id: root
    property int stage: 0
    readonly property string language: Qt.locale().name.slice(0, 2)
    readonly property int phase: stage < 2 ? 0 : stage < 4 ? 1 : 2
    readonly property var messages: language === "uk"
        ? ["Запуск сеансу", "Підготовка робочого столу", "Завантаження панелей"]
        : language === "ru"
        ? ["Запуск сеанса", "Подготовка рабочего стола", "Загрузка панелей"]
        : ["Starting session", "Preparing desktop", "Loading panels"]
    color: "#030714"

    Image {
        anchors.fill: parent
        source: "file:///usr/share/wallpapers/Driftlark/contents/images/1672x941.png"
        fillMode: Image.PreserveAspectCrop
        opacity: 0.32
    }
    Column {
        anchors.centerIn: parent
        spacing: 14
        Image {
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(144, Math.min(root.width, root.height) * 0.15)
            height: width
            source: "file:///usr/share/pixmaps/driftlark.png"
            mipmap: true
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "DriftLark Linux"
            color: "#eff6ff"
            font.pixelSize: 24
            font.weight: Font.DemiBold
        }
        Item {
            width: Math.min(288, root.width * 0.68)
            height: 16
            anchors.horizontalCenter: parent.horizontalCenter
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                height: 5
                radius: 2.5
                color: "#334663"
                Rectangle {
                    width: parent.width * Math.max(0, Math.min(root.stage / 6, 1))
                    height: parent.height
                    radius: parent.radius
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: "#809eff" }
                        GradientStop { position: 1; color: "#63ecff" }
                    }
                    Behavior on width {
                        NumberAnimation { duration: 260; easing.type: Easing.OutCubic }
                    }
                }
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.messages[root.phase]
            color: "#d3e5fc"
            font.pixelSize: 15
        }
    }
}
