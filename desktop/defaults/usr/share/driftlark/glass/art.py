"""Small original vector icons. Render once per device size."""
from style import QIcon,QPixmap,functools
GLYPHS={
'files':('08ebff','0061e5','<path fill="#23bcff" d="M4 20Q4 12 12 12H26L33 18H52Q60 18 60 26V48Q60 56 52 56H12Q4 56 4 48Z"/><rect x="5" y="22" width="54" height="34" rx="7" fill="url(#g)" stroke="#9beeff"/>'),
'web':('37edff','0755c8','<circle cx="32" cy="32" r="25" fill="url(#g)" stroke="#c7ffff"/><ellipse cx="32" cy="32" rx="34" ry="7" transform="rotate(-32 32 32)" stroke="#cfffff" stroke-width="2.5" fill="none"/>'),
'mail':('afcdff','665aea','<path d="M9 18L32 37L55 18" fill="#cadaff" stroke="#544af2" stroke-width="2"/>'),
'music':('ffb64c','ae3405','<path d="M17 28Q22 32 17 36M28 22Q39 32 28 42M40 15Q58 32 40 49" stroke="#ffe7b1" fill="none" stroke-width="6" stroke-linecap="round"/>'),
'terminal':('535f7c','090e1d','<path d="M15 19L29 32L15 45M31 45H49" fill="none" stroke="white" stroke-width="4" stroke-linecap="round"/>'),
'gallery':('606ff0','ffcf85','<circle cx="41" cy="24" r="6" fill="#ffe7ab"/><path d="M4 39L20 25L59 45Q59 59 45 59H18Q4 59 4 39" fill="#5476ca"/><path d="M8 54L45 30L60 41Q59 59 45 59H18Z" fill="#253974"/>'),
'notes':('ffffff','b6cfef','<path d="M5 20H59Q59 5 45 5H19Q5 5 5 20" fill="#ffbc24"/><path d="M10 30H54M10 39H54M10 48H54" stroke="#8094b1" stroke-width="1.5"/>'),
'settings':('9caecb','36415a','<g stroke="#ecf6ff" fill="none"><circle cx="32" cy="32" r="15" stroke-width="8"/><circle cx="32" cy="32" r="20" stroke-width="6" stroke-dasharray="8 7.7"/></g>'),
'trash':('597191','172136','<path d="M13 13L18 55H46L51 13Z" fill="url(#g)" stroke="#dedfff" stroke-width="2"/><ellipse cx="32" cy="13" rx="20" ry="4" stroke="white" fill="#1e3756"/>')}
@functools.lru_cache()
def icon(name):
    if name not in GLYPHS:
        return QIcon.fromTheme(name)
    start,end,shape=GLYPHS[name]
    base='' if name in ('web','files','trash') else '<rect x="4" y="4" width="56" height="56" rx="14" fill="url(#g)" stroke="#c5e8ff"/>'
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 64 64"><defs><linearGradient id="g" x2="0%" y2="100%"><stop stop-color="#{start}"/><stop offset="1" stop-color="#{end}"/></linearGradient></defs>{base}{shape}</svg>'
    img=QPixmap()
    img.loadFromData(svg.encode(),'SVG')
    return QIcon(img)

# Monochrome symbols stay legible if the host icon theme has a different palette.
SYMBOLS={
    'airplane':'M2 13L10 9V4Q12 0 14 4V9L22 13V16L14 14V19L17 21V22L12 21L7 22V21L10 19V14L2 16Z',
    'computer':'M4 4h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V6q0-2 2-2M12 18v3M8 21h8',
    'network-wireless':'M2 9Q12 0 22 9M5 12Q12 6 19 12M8 15Q12 12 16 15M12 19v.2',
    'preferences-system-bluetooth':'M6 7L17 17 12 22V2L17 7 6 17',
    'audio-volume-high':'M3 9H7L12 5V19L7 15H3ZM16 9Q19 12 16 15M19 6Q25 12 19 18',
    'applications-graphics':'M12 2a10 10 0 1 0 0 20a2 2 0 0 0 2-3q-2-4 2-4h2q4 0 4-4Q21 2 12 2M7 10v.5M12 6v.5M17 9v.5M7 15v.5',
    'preferences-desktop-notification':'M5 14V10a7 7 0 0 1 14 0v4l2 3H3ZM10 20q2 3 4 0',
    'input-mouse':'M5 9a7 7 0 0 1 14 0v6a7 7 0 0 1-14 0ZM12 6v4',
    'input-keyboard':'M2 5H22V19H2ZM6 9h.2M10 9h.2M14 9h.2M18 9h.2M6 12h.2M10 12h.2M14 12h.2M18 12h.2M8 15h8',
    'battery':'M2 6H19V18H2ZM22 10v4M6 10v4M10 10v4M14 10v4',
    'configure':'M3 7h3m6 0h9M3 17h9m6 0h3M6 7a3 3 0 1 0 6 0a3 3 0 1 0-6 0M12 17a3 3 0 1 0 6 0a3 3 0 1 0-6 0',
    'user-home':'M2 11L12 3 22 11M5 9V21H10V14H14V21H19V9',
    'folder':'M2 5H10L13 8H22V20H2Z',
    'user-trash':'M3 6H21M9 6V3H15V6M5 6L7 21H17L19 6M10 10V17M14 10V17',
    'document-open-recent':'M4 7A9 9 0 1 1 3 14M3 3V8H8M12 7V12L16 14',
    'drive-harddisk':'M2 15L6 5H18L22 15V19H2ZM2 15H22M18 17h.2',
    'system-shutdown':'M12 2V11M6 6A9 9 0 1 0 18 6',
    'system-lock-screen':'M5 10H19V21H5ZM8 10V7a4 4 0 0 1 8 0v3M12 14V17',
    'weather-clear-night':'M20 15A9 9 0 0 1 9 4A9 9 0 1 0 20 15Z',
    'brightness-high':'M7 12a5 5 0 1 0 10 0a5 5 0 1 0-10 0M12 2V4M12 20V22M2 12H4M20 12H22M5 5L6 6M18 18L19 19M5 19L6 18M18 6L19 5',
    'media-playback-start':'M7 4L20 12 7 20Z',
    'media-skip-forward':'M5 5L16 12 5 19ZM19 5V19',
    'media-skip-backward':'M19 5L8 12 19 19ZM5 5V19'
}

@functools.lru_cache()
def symbol(name,day):
    if name not in SYMBOLS:
        return QIcon.fromTheme(name)
    ink='#183252' if day else '#e2eeff'
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 24 24"><path d="{SYMBOLS[name]}" fill="none" stroke="{ink}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pm=QPixmap()
    return QIcon(pm) if pm.loadFromData(svg.encode(),'SVG') else QIcon.fromTheme(name)
