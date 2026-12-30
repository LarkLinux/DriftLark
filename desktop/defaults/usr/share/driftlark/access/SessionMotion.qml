import QtQuick
import QtCore

// The greeters run outside the shell process. Read its preferences without
// declaring writable Settings keys or depending on the session bus.
QtObject {
    readonly property Settings preferences: Settings {
        location: StandardPaths.writableLocation(StandardPaths.GenericConfigLocation) + "/Driftlark/Glass.conf"
    }
    readonly property bool enabled: String(preferences.value("animations", true)) !== "false"
        && String(preferences.value("reduced", false)) !== "true"
        && preferences.value("profile", "Balanced") !== "Performance"
    readonly property real speed: Math.max(50, Math.min(200, Number(preferences.value("speed", 100)) || 100))
    function ms(base) { return enabled ? Math.round(base * 100 / speed) : 0 }
}
