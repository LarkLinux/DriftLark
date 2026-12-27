loadTemplate("org.kde.plasma.desktop.defaultPanel")
var bars = panels()
for (var i = 0; i < bars.length; ++i) {
    bars[i].hiding = "autohide"
    var launchers = bars[i].widgets("org.kde.plasma.kickoff")
    for (var j = 0; j < launchers.length; ++j) {
        launchers[j].currentConfigGroup = ["General"]
        launchers[j].writeConfig("icon", "driftlark")
    }
}

var screens = desktopsForActivity(currentActivity())
for (var k = 0; k < screens.length; ++k) {
    screens[k].wallpaperPlugin = "org.kde.image"
    screens[k].currentConfigGroup = ["Wallpaper", "org.kde.image", "General"]
    screens[k].writeConfig("Image", "file:///usr/share/wallpapers/Driftlark/contents/images/1672x941.png")
}
