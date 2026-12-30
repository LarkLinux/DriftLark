"""Publish X11 and XWayland dock geometry before KWin maps the window."""
from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtWidgets import QApplication


def strut(edge, screen, root, scale, widget_extent=None):
    # EWMH distances use physical root coordinates, including monitor offsets.
    x,y,w,h=screen
    right,bottom=x+w-1,y+h-1
    values=[0]*12
    if edge=="top" and y==0:
        values[2]=round(34*scale)
        values[8:10]=[x,right]
    if edge=="bottom" and bottom==root[1]-1:
        values[3]=round((widget_extent or 66)*scale)
        values[10:12]=[x,right]
    if edge=="left" and x==0:
        values[0]=round((widget_extent or 66)*scale)
        values[4:6]=[y,bottom]
    return values


def show_panel(widget,edge):
    rect=widget.geometry()
    widget.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus)
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    widget.setGeometry(rect)
    if QApplication.platformName()!="xcb":
        widget.show()
        return
    from Xlib import Xatom,display
    widget.setAttribute(Qt.WidgetAttribute.WA_X11NetWmWindowTypeDock)
    xid=int(widget.winId())
    QApplication.sync()
    conn=display.Display()
    try:
        root=conn.screen().root
        win=conn.create_resource_object("window",xid)
        atom=conn.intern_atom
        screen=widget.screen()
        scale=screen.devicePixelRatio()
        area=screen.geometry()
        bounds=(area.x(),area.y(),round(area.width()*scale),round(area.height()*scale))
        size=root.get_geometry()
        zone=strut(edge,bounds,(size.width,size.height),scale,rect.width()+12 if edge=="left" else rect.height()+12)
        win.change_property(atom("_NET_WM_WINDOW_TYPE"),Xatom.ATOM,32,[atom("_NET_WM_WINDOW_TYPE_DOCK")])
        win.change_property(atom("_NET_WM_DESKTOP"),Xatom.CARDINAL,32,[0xffffffff])
        win.change_property(atom("_NET_WM_STRUT_PARTIAL"),Xatom.CARDINAL,32,zone)
        win.change_property(atom("_NET_WM_STRUT"),Xatom.CARDINAL,32,zone[:4])
        conn.sync()
        widget.show()
        widget.setGeometry(rect)
        QApplication.sync()
    finally:
        conn.close()
    def pin():
        if widget.isVisible():
            request_all_desktops(int(widget.winId()))
    # KWin may finish its initial placement after Qt has mapped the window.
    timer=QTimer(widget)
    timer.setSingleShot(True)
    timer.timeout.connect(pin)
    timer.start(350)


def request_all_desktops(xid):
    from Xlib import X,display
    from Xlib.protocol import event
    conn=display.Display()
    try:
        conn.screen().root.send_event(event.ClientMessage(window=xid,
            client_type=conn.intern_atom("_NET_WM_DESKTOP"),data=(32,[0xffffffff,2,0,0,0])),
            event_mask=X.SubstructureRedirectMask|X.SubstructureNotifyMask)
        conn.sync()
    finally:
        conn.close()


def reserve_dock(widget,area,bottom,floating):
    """Change the work area only when switching modes, never on hover."""
    if QApplication.platformName()!="xcb":
        return
    from Xlib import display,Xatom
    conn=display.Display()
    try:
        win=conn.create_resource_object("window",int(widget.winId()))
        scale=widget.screen().devicePixelRatio()
        root=conn.screen().root.get_geometry()
        bounds=(area.x(),area.y(),round(area.width()*scale),round(area.height()*scale))
        zone=[0]*12 if floating else strut("bottom" if bottom else "left",bounds,
            (root.width,root.height),scale,(widget.height() if bottom else widget.width())+12)
        for name,data in (("_NET_WM_STRUT_PARTIAL",zone),("_NET_WM_STRUT",zone[:4])):
            win.change_property(conn.intern_atom(name),Xatom.CARDINAL,32,data)
        conn.sync()
    finally:
        conn.close()


def icon_target(window,button,home):
    """Supply KWin with stable physical coordinates even when the dock slides away."""
    from Xlib import display,Xatom
    conn=display.Display()
    try:
        scale=button.screen().devicePixelRatio()
        point=home+button.pos()
        origin=button.screen().geometry().topLeft()
        target=[origin.x()+round((point.x()-origin.x())*scale),
                origin.y()+round((point.y()-origin.y())*scale),
                round(button.width()*scale),round(button.height()*scale)]
        window_id=conn.create_resource_object("window",int(window.winId()))
        window_id.change_property(conn.intern_atom("_NET_WM_ICON_GEOMETRY"),Xatom.CARDINAL,32,target)
        conn.sync()
    finally:
        conn.close()
