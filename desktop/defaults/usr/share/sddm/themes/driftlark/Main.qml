import QtQuick
import "../breeze" as Native
import "../../../driftlark/access" as Glass

// Keep the upstream session selector, virtual keyboard and authentication flow.
Native.Main {
    Glass.Frame {
        anchors.fill: parent
        enabled: false
    }
}
