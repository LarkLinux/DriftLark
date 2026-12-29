// Report application IDs only. Titles and document paths stay in KWin.
function publish() {
    const windows = workspace.windowList().filter(w => w.normalWindow && !w.skipTaskbar);
    const names = w => [String(w.desktopFileName || ''), String(w.resourceClass || '')];
    const active = workspace.activeWindow;
    callDBus('org.driftlark.Desktop', '/org/driftlark/Desktop',
             'org.driftlark.Desktop', 'DockState',
             JSON.stringify([windows.map(names), active ? names(active) : []]));
}
workspace.windowAdded.connect(publish);
workspace.windowRemoved.connect(publish);
workspace.windowActivated.connect(publish);
publish();
