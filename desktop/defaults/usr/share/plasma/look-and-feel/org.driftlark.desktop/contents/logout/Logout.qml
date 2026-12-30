import QtQuick
import "../../../../../driftlark/access" as Glass
import QtQuick.Controls as Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.private.sessions

Item {
    id: root
    Glass.SessionMotion { id: motion }
    property bool ready: false
    property bool submitted: false
    Component.onCompleted: ready = true
    width: screenGeometry.width
    height: screenGeometry.height
    signal logoutRequested()
    signal haltRequested()
    signal haltUpdateRequested()
    signal suspendRequested(int spdMethod)
    signal rebootRequested()
    signal rebootRequested2(int opt)
    signal rebootUpdateRequested()
    signal cancelRequested()
    signal lockScreenRequested()
    signal cancelSoftwareUpdateRequested()
    property color backgroundColor: "#040c22"
    readonly property bool allActions: sdtype === ShutdownType.ShutdownTypeDefault
    readonly property bool reboot: maysd && (allActions || sdtype === ShutdownType.ShutdownTypeReboot)
    readonly property bool halt: maysd && (allActions || sdtype === ShutdownType.ShutdownTypeHalt)
    readonly property string lang: Qt.locale().name.slice(0,2)
    function tr(uk, en, ru) { return lang === "uk" ? uk : lang === "ru" ? ru : en }
    property var selected: null
    onSelectedChanged: viewport.contentY = 0
    function reveal(control) {
        const top = control.mapToItem(body, 0, 0).y
        if (top < viewport.contentY) viewport.contentY = top
        else if (top + control.height > viewport.contentY + viewport.height)
            viewport.contentY = top + control.height - viewport.height
    }
    function back() {
        if (submitted) return
        if (!selected) { cancelRequested(); return }
        const previous = selected
        selected = null
        previous.forceActiveFocus(Qt.TabFocusReason)
    }
    function run(action) {
        if (submitted) return
        if (!action || !action.available) { back(); return }
        submitted = true
        switch (action.kind) {
        case "sleep": suspendRequested(2); break
        case "hibernate": suspendRequested(4); break
        case "restart": rebootRequested(); break
        case "restartUpdate": rebootUpdateRequested(); break
        case "off": haltRequested(); break
        case "offUpdate": haltUpdateRequested(); break
        case "logout": logoutRequested(); break
        }
    }
    SessionsModel { id: sessions; includeUnusedSessions: false }
    Shortcut { sequence: "Escape"; onActivated: root.back() }
    Rectangle { anchors.fill: parent; color: root.backgroundColor }
    Image {
        anchors.fill: parent
        source: "../../../../../wallpapers/Driftlark/contents/images/1672x941.png"
        fillMode: Image.PreserveAspectCrop
        opacity: !root.ready || root.submitted ? 0 : root.selected ? 0.45 : 0.72
        Behavior on opacity { NumberAnimation { duration: motion.ms(210); easing.type: Easing.OutCubic } }
    }
    component Choice: Controls.Button {
        scale: down ? 0.96 : hovered ? 1.025 : 1
        Behavior on scale { NumberAnimation { duration: motion.ms(105); easing.type: Easing.OutCubic } }
        opacity: root.ready && !root.selected ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: motion.ms(175) } }
        id: choice
        objectName: "choice-" + kind
        onActiveFocusChanged: if (activeFocus) root.reveal(choice)
        required property string kind
        required property string symbol
        required property bool available
        property color tint: "#89ecff"
        visible: available
        hoverEnabled: true
        Layout.fillWidth: true
        Layout.preferredHeight: Math.max(root.height < 630 ? 88 : 116, glyph.height + label.implicitHeight + 30)
        Layout.minimumWidth: 0
        Layout.preferredWidth: 140
        onClicked: {
            if (root.selected) return
            root.selected = choice
            commands.itemAt(0).forceActiveFocus(Qt.TabFocusReason)
        }
        Keys.onReturnPressed: clicked()
        background: Rectangle {
            radius: 21
            border.color: choice.visualFocus || choice.hovered ? choice.tint : "#4ca8c8ee"
            border.width: choice.visualFocus ? 2 : 1
            gradient: Gradient {
                GradientStop { position: 0; color: choice.down ? "#45244565" : choice.hovered ? "#805072a1" : "#60436490" }
                GradientStop { position: 1; color: "#66111f3b" }
            }
        }
        contentItem: Column {
            spacing: 6
            topPadding: Math.max(0, (height - glyph.height - label.height - spacing)/2)
            Kirigami.Icon {
                id: glyph
                anchors.horizontalCenter: parent.horizontalCenter
                width: root.height < 630 ? 27 : 34
                height: width
                source: choice.symbol
                isMask: true
                color: choice.tint
            }
            Text {
                id: label
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                font.pixelSize: 15
                font.weight: Font.Medium
                wrapMode: Text.Wrap
                color: "#f5faff"
                text: choice.text
            }
        }
    }
    component Note: Text {
        Layout.fillWidth: true
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        color: "#d0e4ff"
        font.pixelSize: 15
        textFormat: Text.PlainText
    }
    Rectangle {
        id: pane
        objectName: "sessionPane"
        enabled: !root.submitted
        opacity: root.ready && !root.submitted ? 1 : 0
        scale: root.ready && !root.submitted ? 1 : 0.96
        Behavior on opacity { NumberAnimation { duration: motion.ms(175); easing.type: Easing.OutCubic } }
        Behavior on scale { NumberAnimation { duration: motion.ms(215); easing.type: Easing.OutCubic } }
        Behavior on width { enabled: root.ready; NumberAnimation { duration: motion.ms(220); easing.type: Easing.InOutCubic } }
        Behavior on height { enabled: root.ready; NumberAnimation { duration: motion.ms(220); easing.type: Easing.InOutCubic } }
        anchors.centerIn: parent
        width: Math.min(root.width - 32, root.selected ? 440 : Math.max(380, grid.columns * 160 + 56))
        height: Math.min(root.height - 24, body.implicitHeight + 52)
        radius: 34
        border.color: "#84aacdf8"
        gradient: Gradient {
            GradientStop { position: 0; color: "#f12a4267" }
            GradientStop { position: 0.42; color: "#ed132643" }
            GradientStop { position: 1; color: "#ef0a142b" }
        }
        Flickable {
            id: viewport
            contentHeight: body.implicitHeight
            boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.VerticalFlick
            Controls.ScrollBar.vertical: Controls.ScrollBar {}
            anchors.fill: parent
            anchors.margins: 22
            contentWidth: width
            clip: true
            ColumnLayout {
                id: body
                width: viewport.width
                spacing: root.height < 630 ? 12 : 18
                Image {
                    Layout.alignment: Qt.AlignHCenter
                    source: "../../../../../pixmaps/driftlark.png"
                    sourceSize: Qt.size(46,46)
                    mipmap: true
                }
                Note {
                    text: root.selected ? root.selected.text + "?" : root.tr("Живлення та сеанс","Power and session","Питание и сеанс")
                    font.pixelSize: root.width < 500 ? 22 : 27
                    font.weight: Font.DemiBold
                    color: "white"
                }
                Note {
                    visible: sessions.count > 1 && (root.halt || root.reboot)
                    text: root.tr("Інші користувачі можуть втратити незбережені зміни.","Other signed-in users may lose unsaved work.","Другие пользователи могут потерять несохранённые данные.")
                }
                Note {
                    visible: rebootToFirmwareSetup || rebootToBootLoaderMenu
                    text: rebootToFirmwareSetup ? root.tr("Після перезапуску відкриються налаштування UEFI.","Restart opens firmware settings.","После перезапуска откроются настройки UEFI.") :
                        root.tr("Після перезапуску відкриється меню завантаження.","Restart opens the boot menu.","После перезапуска откроется меню загрузки.")
                }
                GridLayout {
                    id: grid
                    visible: !root.selected
                    Layout.fillWidth: true
                    columnSpacing: 10
                    rowSpacing: 10
                    readonly property int countAvailable: children.filter(c => c.available).length
                    columns: Math.max(1, Math.min(countAvailable, root.width < 620 ? 2 : root.width < 880 ? 3 : 5))
                    uniformCellWidths: true
                    Choice { kind: "sleep"; symbol: "system-suspend"; available: root.allActions && spdMethods.SuspendState; text: root.tr("Сон","Sleep","Сон") }
                    Choice { kind: "hibernate"; symbol: "drive-harddisk"; available: root.allActions && spdMethods.HibernateState; text: root.tr("Гібернація","Hibernate","Гибернация") }
                    Choice { kind: "logout"; symbol: "system-log-out"; available: canLogout && (root.allActions || sdtype === ShutdownType.ShutdownTypeNone); text: root.tr("Вийти","Log out","Выйти") }
                    Choice { kind: "restartUpdate"; symbol: "system-reboot"; available: root.reboot && softwareUpdatePending; text: root.tr("Оновити й перезапустити","Update and restart","Обновить и перезапустить") }
                    Choice { kind: "restart"; symbol: "system-reboot"; available: root.reboot; text: root.tr("Перезапустити","Restart","Перезапустить") }
                    Choice { kind: "offUpdate"; symbol: "system-shutdown"; available: root.halt && softwareUpdatePending; text: root.tr("Оновити й вимкнути","Update and shut down","Обновить и выключить") }
                    Choice { kind: "off"; Layout.columnSpan: grid.countAvailable % grid.columns === 1 ? grid.columns : 1; symbol: "system-shutdown"; available: root.halt; text: root.tr("Вимкнути","Shut down","Выключить"); tint: "#ffadad" }
                }
                RowLayout {
                    Layout.alignment: Qt.AlignHCenter
                    spacing: 12
                    Repeater {
                        id: commands
                        model: 2
                        Controls.Button {
                            id: command
                            scale: down ? 0.96 : 1
                            Behavior on scale { NumberAnimation { duration: motion.ms(95) } }
                            onActiveFocusChanged: if (activeFocus) root.reveal(command)
                            required property int index
                            objectName: accept ? "confirm" : "cancel"
                            property bool accept: index === 1
                            visible: !accept || root.selected !== null
                            text: accept ? root.tr("Підтвердити","Confirm","Подтвердить") : root.tr("Скасувати","Cancel","Отмена")
                            implicitHeight: 42
                            implicitWidth: Math.min(146, (pane.width - 60)/2)
                            onClicked: accept ? root.run(root.selected) : root.back()
                            Keys.onReturnPressed: clicked()
                            background: Rectangle {
                                radius: 21
                                Behavior on color { ColorAnimation { duration: motion.ms(115) } }
                                color: command.down ? "#699cc4" : command.accept ? "#77e5ff" : command.hovered ? "#46628a" : "#30476a"
                                border.color: command.visualFocus ? "white" : "#85c3e2fa"
                                border.width: command.visualFocus ? 2 : 1
                            }
                            contentItem: Text {
                                text: command.text
                                color: command.accept ? "#06172d" : "white"
                                font.pixelSize: 15
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                            }
                        }
                    }
                }
            }
        }
    }
}
