// Liquid Glass owns the dock and status panels in new sessions.
var screens = desktopsForActivity(currentActivity())
for (var k = 0; k < screens.length; ++k) {
    screens[k].wallpaperPlugin = "org.kde.image"
    screens[k].currentConfigGroup = ["Wallpaper", "org.kde.image", "General"]
    screens[k].writeConfig("Image", "file:///usr/share/wallpapers/Driftlark/contents/images/1672x941.png")
}
