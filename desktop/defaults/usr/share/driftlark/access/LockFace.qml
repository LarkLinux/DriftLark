import QtQuick

// KScreenLocker owns focus, authentication and session actions.
Item {
    id: face
    property bool login: false
    SessionMotion { id: motion }
    property Item prompt: null
    readonly property bool entering: !login && prompt !== null && prompt.lockScreenUiVisible === true
    // Plasma 6 exposes the existing password control on MainBlock. Only skin
    // a known layout. Other versions retain their native controls unchanged.
    function decorate(item) {
        if (!item) return false
        if (item.mainPasswordBox && item.mainPasswordBox.parent) {
            const field = item.mainPasswordBox
            const row = field.parent
            if (row.children.length !== 2 || row.children[0] !== field) return false
            const button = row.children[1]
            if (button.background === undefined || button.icon === undefined ||
                    field.background === undefined || field.showPassword === undefined) return false
            const entry = shell.createObject(field, {control: field})
            const action = submit.createObject(button, {control: button})
            if (!entry || !action) return false
            if (item.lockScreenUiVisible !== undefined) face.prompt = item
            field.background = entry
            field.color = "#ffffff"
            field.placeholderTextColor = "#c1d5ed"
            field.leftPadding = 20
            field.font.pointSize = 12
            button.background = action
            button.icon.color = "#ffffff"
            button.icon.width = 20
            button.icon.height = 20
            row.spacing = 10
            return true
        }
        for (const child of item.children)
            if (decorate(child)) return true
        return false
    }
    Timer {
        property int attempts: 0
        interval: 200
        running: true
        repeat: true
        onTriggered: if ((face.Window.window && face.decorate(face.Window.window.contentItem)) || ++attempts >= 25) stop()
    }
    Component {
        id: shell
        Rectangle {
            required property Item control
            implicitHeight: face.height < 580 ? 40 : 48
            radius: height / 2
            Behavior on border.color { ColorAnimation { duration: motion.ms(115) } }
            border.color: control.activeFocus ? "#80eaff" : "#7895bc"
            gradient: Gradient {
                GradientStop { position: 0; color: "#ee243e62" }
                GradientStop { position: 1; color: "#f1091731" }
            }
        }
    }
    Component {
        id: submit
        Rectangle {
            required property Item control
            radius: height / 2
            Behavior on border.color { ColorAnimation { duration: motion.ms(115) } }
            border.color: control.activeFocus ? "white" : "#94efff"
            border.width: control.activeFocus ? 3 : 1
            opacity: control.enabled ? 1 : 0.5
            scale: control.down ? 0.92 : 1
            Behavior on scale { NumberAnimation { duration: motion.ms(100); easing.type: Easing.OutCubic } }
            Behavior on opacity { NumberAnimation { duration: motion.ms(130) } }
            gradient: Gradient {
                GradientStop { position: 0; color: control.down ? "#46a6ed" : "#2586b4" }
                GradientStop { position: 1; color: control.hovered ? "#10638f" : "#144c88" }
            }
        }
    }

    property date now: new Date()
    readonly property int sizeUnit: Math.floor(Math.min(width / 4, height * 0.148, Math.max(28, (height * 0.45 - 154) / 1.74), 188))
    readonly property string day: now.toLocaleDateString(Qt.locale(), "dddd, d MMMM")

    Timer {
        interval: Math.max(250, 60000 - face.now.getSeconds() * 1000 - face.now.getMilliseconds())
        running: face.visible
        repeat: true
        onTriggered: face.now = new Date()
    }
    onVisibleChanged: if (visible) now = new Date()

    Rectangle {
        anchors.fill: parent
        visible: !face.login
        opacity: face.entering ? 1 : 0.68
        Behavior on opacity { NumberAnimation { duration: motion.ms(310); easing.type: Easing.InOutCubic } }
        gradient: Gradient {
            GradientStop { position: 0; color: "#ab03091f" }
            GradientStop { position: 0.32; color: "#52051534" }
            GradientStop { position: 0.54; color: "#93020a22" }
            GradientStop { position: 0.73; color: "#12010b21" }
            GradientStop { position: 1; color: "#7301081c" }
        }
    }
    Column {
        id: clock
        objectName: "lockClock"
        property real presence: 0
        Component.onCompleted: presence = 1
        Behavior on presence { NumberAnimation { duration: motion.ms(face.login ? 460 : 320); easing.type: Easing.OutCubic } }
        property real compact: face.entering ? 1 : 0
        Behavior on compact { NumberAnimation { duration: motion.ms(260); easing.type: Easing.InOutCubic } }
        transformOrigin: Item.Top
        opacity: presence * (1 - compact * 0.19)
        scale: 0.96 + 0.04 * presence - compact * 0.12
        anchors.horizontalCenter: parent.horizontalCenter
        visible: parent.height >= 440
        y: parent.height * 0.043
        width: parent.width * 0.92
        spacing: Math.round(face.sizeUnit * 0.045)
        Image {
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.round(face.sizeUnit * 0.37)
            height: width
            mipmap: true
            source: "../../pixmaps/driftlark.png"
        }
        Text {
            width: parent.width
            height: Math.round(face.sizeUnit * 0.29)
            text: face.day.charAt(0).toLocaleUpperCase() + face.day.slice(1)
            font.pixelSize: Math.round(face.sizeUnit * 0.21)
            font.weight: Font.Medium
            fontSizeMode: Text.Fit
            minimumPixelSize: 10
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            color: "#c9e6ff"
        }
        Text {
            width: parent.width
            height: face.sizeUnit
            text: Qt.formatTime(face.now, "HH:mm")
            font.pixelSize: face.sizeUnit
            font.letterSpacing: -face.sizeUnit * 0.045
            font.weight: Font.DemiBold
            fontSizeMode: Text.HorizontalFit
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            color: "#f4faff"
            style: Text.Raised
            styleColor: "#6d9fe6"
        }
    }
}
