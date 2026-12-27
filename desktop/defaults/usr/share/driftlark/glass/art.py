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
