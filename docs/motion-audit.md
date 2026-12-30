# DriftLark motion audit

## Ownership

KWin owns window placement, compositor damage, presentation, workspaces and input gestures.
Glass uses Qt Widgets on X11/XWayland, including its two panel surfaces. The shell reports
a work area with EWMH struts. Its KWin script passes application identifiers and transient
window UUIDs to the session bus. It does not export documents, window titles or screenshots.
The panel API accepts window activity and shortcut requests from the current KWin owner only.

The Qt motion module keeps one animation per widget and channel, samples the current value
on interruption and releases stopped tracks. Qt schedules interpolation by elapsed time.
There is no separate polling renderer. Qt Widgets paint with QPainter. The compositor owns
GPU effects. A Qt timeline does not guarantee a new frame on every high refresh cycle.

SDDM, the Plasma lock screen, logout and Plymouth run outside the Python application.
Their transitions use QML and the Plymouth progress callback. Authentication stays with
the native greeters. No code captures a protected desktop or postpones authentication.

## Interaction inventory

| Surface | Current implementation | Remaining work |
| --- | --- | --- |
| Fill and fullscreen | Native maximize, Meta+F for work area below the bar, application fullscreen remains independent | Retest mixed scales, maximized restore and output removal. Animate the special mode through a compositor effect |
| Dock | Edge reveal, animated position and indicators, zoom and press response, Unity launcher progress, KWin activation by UUID | Drag, Escape, lifecycle pulse and interrupted resize tested or implemented. Check pin changes under mixed scaling |
| Window selection | KWin WindowView group by UUID, numbered menu on D-Bus error | Wayland group activation tested. Check the fallback without compositing |
| Minimize | DriftLark Genie, 340 ms default. KWin offscreen mesh, dock targets by UUID and X11 icon geometry | Unmatched clients use KWin icon geometry or the bottom of the screen. Test mixed DPI |
| Window lifecycle | KWin scale, maximize, slide, fading popups, desktop aperture and overview defaults. QML frame focus transition | Custom snap outline verified. Check shadows, modal dimming, Alt+Tab, visual stacking and corner clipping with real compositing |
| Launcher, desktops, controls, notifications | Reversible flyout track, one interactive owner, Escape, focus and click handling, notification entry | Banner dismissal and filtered refresh implemented. Independent calendar, tray, device surfaces and nested menu reversals need further coverage |
| Workspaces | Native slide and overview, active number fade | Interactive gesture cancellation, moving, sorting and removing workspaces require Wayland tests |
| Settings | Transition between categories, animated switch, hover, focus, wheel scroll, color and wallpaper blending on Glass surfaces | Glass crossfades visible client surfaces. Native wallpaper and external application transitions are separate |
| Files | Directory and view fades, spatial sort in grid and list modes, shared button and menu feedback | Tab indicator, selection reversal, drag pixmap and byte progress for regular copies implemented. Directory byte totals remain open |
| Installer | Shared controls and phase progress interpolation | Test a full installation separately. Never infer byte progress from phase number |
| Other applications | Window manager effects only for foreign toolkits | LarkTerminal uses GTK transitions for buttons, tabs and scrollbar at startup. Review software management separately |
| Login and lock | SDDM entry, logo and clock entry, password focus and failed login feedback | Verify account changes, pending state, successful unlock and protected handoff with the actual greeter |
| Logout and boot | Reversible confirmation geometry, submission guard and dimming, existing Plymouth indicator with logo ramp | Test boot, shutdown and suspend on actual display hardware |
| Accessibility | Performance, Balanced and Enhanced, speed, window effects, minimize selection, auto-hide, magnification, reduced motion | Settings cover Glass and selected KWin effects. Lock and logout read the Glass preferences on startup. Plymouth and third-party apps have separate policies |

## Verification

Run qa/glass_motion.py in a temporary Qt configuration. It exercises four window widths
(640, 768, 1024 and 1440), interruption, 101 toggles, reduced motion and the disabled path.
Run qa/glass_panels.py only in a disposable KWin X11 session with its own D-Bus, HOME,
XDG_CONFIG_HOME, XDG_DATA_HOME and XDG_CACHE_HOME. Set DRIFTLARK_ISOLATED_KWIN=1.
Set DRIFTLARK_TEST_ACCEL=1 with kglobalacceld running to exercise Meta+F, dock overlay,
geometry restoration and a separate test client. This test changes virtual desktops.

VirtualBox Debian amd64, KWin X11 and Xvfb 1280 × 800 passed both the accelerator and
panel tests with process exit 0. The isolated builder lacks the complete Plasma Overview
QML stack. Tests exercise geometry and state, not the visual quality of GPU effects.
The standalone offscreen settings probe reported 65,892 KiB RSS and 0.0035 CPU seconds
in a one-second idle sample. This is not an OS benchmark or a sustained-load measurement.

Release checks still needed include a full Wayland desktop session, real login and logout, physical
monitors at 60–240 Hz, fractional scaling and hotplug, VRR, GPU frame times, memory
growth over long sessions, suspend/resume and constrained hardware. Do not infer
frame pacing from the offscreen tests.

## Wayland verification on VirtualBox

A separate run used Debian amd64, KWin 6.3.6 with a virtual 1280 × 800 output,
OpenGL on SVGA3D, Glass under XWayland and two native Wayland test clients.
The desktop package now contains a native amd64 plugin. Rebuild it against the
target KWin ABI with kwin-dev installed. Magic Lamp and Scale remain selectable.

In a disposable session with private XDG directories and session bus, enable
DRIFTLARK_ISOLATED_KWIN=1 and QT_LOGGING_RULES='driftlark.*.debug=true'.
Use the packaged kwinrc and plugin. Start qa/glass_wayland.py with the xcb
Qt platform under kwin_wayland --virtual --xwayland. Append status=0 to the
client log only on success. Run qa/check_wayland_motion.py with the client
and compositor logs, in that order. The fixture expects a browser dock entry.

The run verified persisted reorder, Escape cancellation, synthetic precision scroll
gestures, KWin WindowView activation, snap bounds with a 5 px inset and mesh
deformation to a hidden 40 px icon at (551, 747). The reverse started at phase
0.244 in the final run. These checks verify compositor state and geometry.
Physical touchpad input, including KWin three- and four-finger gestures, needs
hardware testing. The nested session did not measure VRR or frame pacing.

## Shell regression pass

The extracted desktop package ran in a private 1280 × 800 KWin Wayland session
with XWayland for Glass and native Wayland clients for grouped previews.
The test exercises selection cancellation, tab switching, grid reversal,
a threaded copy into a temporary directory, banner interruption, search
preservation and rapid dock resizing. Device sync must emit no hardware writes.
LarkTerminal mapped one GTK Wayland tab with VTE. The test did not replace
the installed desktop or exercise a real lock or shutdown transition.
Native Qt settings captures used widths 1440, 1024, 768 and 620. The window
minimum clamps a request for 390 to 620.

## File sorting, palette and session checks

Sorting reuses the model items. The motion track retains positions only for
visible entries and stops on scroll, filter, resize or direct manipulation.
Lists over 1,500 entries sort without interpolation. The palette transition
uses a shared 12 megapixel budget per change for visible Glass surfaces in
the current process. It excludes masked entry fields and minimized windows.

Run qa/glass_wayland.py --shell-only inside the isolated KWin fixture to test
client transitions without requiring OpenGL effects. Use the full invocation
for Genie, grouped previews and the outline. The shell runs through XWayland.
Run qa/session_motion.py with the extracted usr/share path and the Wayland
Qt platform inside the private session. It drives a prompt visibility fixture
and the packaged logout component. Its confirmation signal has no connection
to the session manager. Separately launch kscreenlocker_greet --testing
--immediateLock and ksmserver-logout-greeter --windowed --lookandfeel
org.driftlark.desktop with the extracted data and the packaged kscreenlockerrc.
These checks do not authenticate, unlock a real desktop or end a user session.
