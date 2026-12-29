"""Check replacement, explicit dismissal and expiry in a Glass test session."""
from gi.repository import Gio, GLib


def run():
    service = 'org.freedesktop.Notifications'
    path = '/org/freedesktop/Notifications'
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    closed = {}
    loop = GLib.MainLoop()

    def call(method, signature, args):
        params = GLib.Variant(signature, args)
        return bus.call_sync(service, path, service, method, params, None,
                             Gio.DBusCallFlags.NONE, 3000, None).unpack()

    def send(message, replace=0, timeout=0):
        hints = {'transient': GLib.Variant('b', True)}
        return call('Notify', '(susssasa{sv}i)', (
            'Glass QA', replace, 'folder', 'Glass QA', message, [], hints, timeout))[0]

    def on_close(conn, sender, obj, iface, signal, args):
        identifier, reason = args.unpack()
        closed[identifier] = reason
        if first in closed and second in closed:
            loop.quit()

    token = bus.signal_subscribe(service, service, 'NotificationClosed', path, None,
                                 Gio.DBusSignalFlags.NONE, on_close)
    try:
        first = send('Initial')
        assert first and send('Replaced', first) == first
        call('CloseNotification', '(u)', (first,))
        second = send('Expires', timeout=350)
        assert second and second != first
        GLib.timeout_add(4000, loop.quit)
        loop.run()
        assert closed.get(first) == 3 and closed.get(second) == 1, closed
        print('Notification IDs and close reasons passed')
    finally:
        bus.signal_unsubscribe(token)


if __name__ == '__main__':
    run()
