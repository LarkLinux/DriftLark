"""Small original vector icons. Render once per device size."""
from style import QIcon,QPixmap,functools
GLYPHS={
'files':('08ebff','0061e5','<path fill="#23bcff" d="M4 21Q4 12 13 12H23C28 12 29 18 35 18H51Q60 18 60 27V46Q60 56 50 56H14Q4 56 4 46Z"/><rect x="4.75" y="22" width="54.5" height="33.5" rx="8.5" fill="url(#g)" stroke="#82e8ff" stroke-width="1.25"/>'),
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
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 64 64"><defs><linearGradient id="g" x2="0%" y2="100%"><stop stop-color="#{start}"/><stop offset="1" stop-color="#{end}"/></linearGradient></defs>{base}{shape}</svg>'
    img=QPixmap()
    img.loadFromData(svg.encode(),'SVG')
    return QIcon(img)

# Monochrome symbols stay legible if the host icon theme has a different palette.
SYMBOLS={
    'workspaces':'M8 7H5Q2 7 2 10V17Q2 20 5 20H14Q17 20 17 17V10Q17 7 14 7ZM7 4H18Q22 4 22 8V15',
    'workspace':'M6 5H18Q22 5 22 9V15Q22 19 18 19H6Q2 19 2 15V9Q2 5 6 5Z',
    'workspace-active':'M6 5H18Q22 5 22 9V15Q22 19 18 19H6Q2 19 2 15V9Q2 5 6 5Z',
    'close':'M6 6L18 18M18 6L6 18',
    'back':'M15 5L8 12L15 19',
    'forward':'M9 5L16 12L9 19',
    'up':'M5 11L12 4L19 11M12 4V20',
    'new-tab':'M12 4V20M4 12H20',
    'more':'M4 12h.2M12 12h.2M20 12h.2',
    'list':'M4 6h.2M4 12h.2M4 18h.2M9 6H21M9 12H21M9 18H21',
    'grid':'M4 4H10V10H4ZM14 4H20V10H14ZM4 14H10V20H4ZM14 14H20V20H14Z',
    'folder-add':'M3 18V7Q3 5 5 5H10L13 8H19Q21 8 21 10V18Q21 20 19 20H5Q3 20 3 18ZM9 14H15M12 11V17',
    'documents':'M6 3H14L19 8V21H6ZM14 3V8H19M9 12H16M9 16H14',
    'downloads':'M12 3V15M7 10L12 15L17 10M4 16V18Q4 21 7 21H17Q20 21 20 18V16',
    'pictures':'M6 4H18Q21 4 21 7V17Q21 20 18 20H6Q3 20 3 17V7Q3 4 6 4ZM3 16L9 10L16 17M14 15L17 12L21 16M16 8h.3',
    'videos':'M5 5H19Q22 5 22 8V16Q22 19 19 19H5Q2 19 2 16V8Q2 5 5 5ZM10 9L15 12L10 15Z',
    'music-note':'M9 17V6L20 3V14M9 10L20 7M9 17a3 3 0 1 0 0 .1M20 14a3 3 0 1 0 0 .1',
    'airplane':'M2 13L10 9V4Q12 0 14 4V9L22 13V16L14 14V19L17 21V22L12 21L7 22V21L10 19V14L2 16Z',
    'computer':'M4 4h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V6q0-2 2-2M12 18v3M8 21h8',
    'network-wireless':'M2 9Q12 0 22 9M5 12Q12 6 19 12M8 15Q12 12 16 15M12 19v.2',
    'preferences-system-bluetooth':'M6 7L17 17 12 22V2L17 7 6 17',
    'audio-volume-muted':'M3 9H7L12 5V19L7 15H3ZM16 9L22 15M22 9L16 15',
    'audio-input-microphone':'M9 6A3 3 0 0 1 15 6V11A3 3 0 0 1 9 11ZM5 10V11A7 7 0 0 0 19 11V10M12 18V22M9 22H15',
    'microphone-sensitivity-muted':'M9 5Q10 3 12 3Q15 3 15 6V10M9 9V11Q9 14 12 14Q13 14 14 13M5 10V11A7 7 0 0 0 17 16M19 12V10M12 18V22M9 22H15M3 3L21 21',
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
    'media-playback-pause':'M8 5V19M16 5V19',
    'media-playback-start':'M7 4L20 12 7 20Z',
    'media-skip-forward':'M5 5L16 12 5 19ZM19 5V19',
    'media-skip-backward':'M19 5L8 12 19 19ZM5 5V19'
}

@functools.lru_cache()
def symbol(name,day):
    if name not in SYMBOLS:
        return QIcon.fromTheme(name)
    ink='#183252' if day else '#e2eeff'
    if name=='workspace-active':
        ink='#006488' if day else '#63e4ff'
    fill=('#007da5' if day else '#39dcff') if name=='workspace-active' else 'none'
    weight=3.2 if name=='more' else 1.8
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 24 24"><path d="{SYMBOLS[name]}" fill="{fill}" fill-opacity="0.38" stroke="{ink}" stroke-width="{weight}" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pm=QPixmap()
    return QIcon(pm) if pm.loadFromData(svg.encode(),'SVG') else QIcon.fromTheme(name)
