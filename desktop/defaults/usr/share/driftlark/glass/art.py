"""Small original vector icons. Render once per device size."""
from style import QIcon,QPixmap,functools
from vectors import GLYPHS,SYMBOLS,glyph_svg,symbol_svg
@functools.lru_cache()
def icon(name):
    if name not in GLYPHS:
        return QIcon.fromTheme(name)
    svg=glyph_svg(name)
    img=QPixmap()
    img.loadFromData(svg.encode(),'SVG')
    return QIcon(img)

# Monochrome symbols stay legible if the host icon theme has a different palette.
@functools.lru_cache()
def symbol(name,day):
    if name not in SYMBOLS:
        return QIcon.fromTheme(name)
    svg=symbol_svg(name,day)
    pm=QPixmap()
    return QIcon(pm) if pm.loadFromData(svg.encode(),'SVG') else QIcon.fromTheme(name)
