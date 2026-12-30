// Report application IDs only. Titles and document paths stay in KWin.
function pinPanels() {
    for (const w of workspace.windowList()) {
        if (w.dock && !w.onAllDesktops && ["Driftlark", "Status", "Dock", "Стан", "Док", "Статус", "Панель приложений"].includes(w.caption)) {
            w.onAllDesktops = true;
        }
    }
}
workspace.desktopsChanged.connect(pinPanels);
workspace.currentDesktopChanged.connect(pinPanels);
// Keep geometry and native window objects inside KWin.
const expanded = new Map();
const uid = w => String(w.internalId);
function publish() {
    pinPanels();
    const windows = workspace.windowList().filter(w => w.normalWindow && !w.skipTaskbar);
    const names = w => [String(w.desktopFileName || ''), String(w.resourceClass || '')];
    const active = workspace.activeWindow;
    const overlay = windows.some(w => expanded.has(uid(w)) && !w.minimized &&
        (w.onAllDesktops || w.desktops.includes(workspace.currentDesktop)));
    callDBus('org.driftlark.Desktop', '/org/driftlark/Desktop',
             'org.driftlark.Desktop', 'DockState',
             JSON.stringify([windows.map(names), active ? names(active) : [], overlay,
                             windows.map(w => uid(w)), active ? uid(active) : ""]));
}
function fillScreen(w) {
    const area = w.output.geometry;
    w.frameGeometry = {x:area.x, y:area.y+34, width:area.width, height:area.height-34};
}
function observe(w) {
    if (!w.normalWindow) return;
    w.minimizedChanged.connect(publish);
    w.desktopsChanged.connect(publish);
    w.interactiveMoveResizeStarted.connect(function() {
        if (expanded.delete(uid(w))) publish();
    });
    w.maximizedChanged.connect(function() {
        if (w.maximizeMode && expanded.delete(uid(w))) publish();
    });
    w.outputChanged.connect(function() {
        if (expanded.has(uid(w)) && !w.move && !w.resize && !w.fullScreen) fillScreen(w);
    });
    w.fullScreenChanged.connect(function() {
        if (!w.fullScreen && expanded.has(uid(w))) fillScreen(w);
        publish();
    });
}
registerShortcut("DriftLark Full Screen", "DriftLark Full Screen", "Meta+F", function() {
    const w = workspace.activeWindow;
    if (!w || !w.normalWindow || !w.resizeable || w.fullScreen) return;
    const key = uid(w);
    const saved = expanded.get(key);
    if (saved) {
        expanded.delete(key);
        if (saved.mode) w.setMaximize(Boolean(saved.mode & 1), Boolean(saved.mode & 2));
        else w.frameGeometry = saved.rect;
    } else {
        const rect = w.frameGeometry;
        expanded.set(key, {rect:{x:rect.x,y:rect.y,width:rect.width,height:rect.height}, mode:Number(w.maximizeMode)});
        if (w.maximizeMode) w.setMaximize(false,false);
        fillScreen(w);
    }
    publish();
});
registerShortcut("DriftLark Dock Action", "DriftLark Dock Action", "", function() {
    callDBus("org.driftlark.Desktop","/org/driftlark/Desktop","org.driftlark.Desktop","TakeAction",function(id) {
        const w = workspace.windowList().find(item => uid(item) === id);
        if (!w || !w.normalWindow || w.skipTaskbar) return;
        if (workspace.activeWindow === w && !w.minimized && w.minimizable) w.minimized = true;
        else {
            if (w.minimized) w.minimized = false;
            workspace.activeWindow = w;
        }
        publish();
    });
});
workspace.windowList().forEach(observe);
workspace.windowAdded.connect(function(w) { observe(w); publish(); });
workspace.windowRemoved.connect(function(w) { expanded.delete(uid(w)); publish(); });
workspace.currentDesktopChanged.connect(publish);
workspace.windowActivated.connect(publish);
publish();

// KWin owns the shortcuts so they also work while another app has focus.
function bind(key, action, title) {
    registerShortcut("DriftLark " + action, title, "Meta+" + key, function() {
        callDBus("org.driftlark.Desktop", "/org/driftlark/Desktop",
                 "org.driftlark.Desktop", "Shortcut", action);
    });
}
bind("E", "files", "LarkFiles");
bind("I", "settings", "LarkSettings");
bind("A", "controls", "DriftLark Control Center");
bind("N", "notices", "DriftLark Notifications");

bind("Ctrl+Space", "spaces", "DriftLark Desktops");
bind("Space", "launcher", "DriftLark Applications");
bind("Ctrl+D", "newSpace", "DriftLark New Desktop");
bind("Ctrl+F4", "closeSpace", "DriftLark Close Desktop");
