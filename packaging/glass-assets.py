"""Install the same DriftLark vectors in Qt, GTK and the Plasma shell."""
from pathlib import Path
import subprocess
import sys
import tempfile

root=Path(sys.argv[1])/'usr/share/icons/DriftLark'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'desktop/defaults/usr/share/driftlark/glass'))
from vectors import SYMBOLS,glyph_svg,symbol_svg

groups={'apps':'Applications','places':'Places','actions':'Actions','status':'Status','mimetypes':'MimeTypes'}
aliases={
    'files':'system-file-manager org.driftlark.Files org.kde.dolphin',
    'settings':'preferences-system org.driftlark.Settings systemsettings systemsettings5',
    'terminal':'utilities-terminal org.driftlark.Terminal org.kde.konsole',
    'web':'firefox firefox-esr org.mozilla.firefox internet-web-browser',
    'gallery':'org.kde.gwenview gwenview image-viewer',
    'music':'vlc org.videolan.vlc multimedia-player',
    'notes':'org.kde.kate kate accessories-text-editor',
    'mail':'internet-mail mail-client',
    'archive':'ark org.kde.ark utilities-archiver',
    'reader':'okular org.kde.okular application-pdf-viewer',
    'capture':'spectacle org.kde.spectacle',
    'monitor':'org.kde.plasma-systemmonitor utilities-system-monitor plasma-systemmonitor',
    'wallet':'kwalletmanager kwalletmanager5 org.kde.kwalletmanager5',
    'write':'libreoffice-writer libreoffice-startcenter libreoffice-main',
    'sheet':'libreoffice-calc',
    'deck':'libreoffice-impress',
    'calculator':'kcalc org.kde.kcalc accessories-calculator',
}
folders={'files':'folder folder-open folder-blue folder-home user-home user-desktop',
         'trash':'user-trash user-trash-full'}
special={'folder-documents':'documents','folder-download':'downloads','folder-pictures':'pictures',
         'folder-videos':'videos','folder-music':'music-note'}
actions={'go-previous':'back','go-next':'forward','go-up':'up','window-close':'close',
         'tab-new':'new-tab','folder-new':'folder-add','view-grid':'grid','view-list-details':'list',
         'view-more':'more','preferences-desktop':'computer'}
formats={'application-pdf':'reader','application-zip':'archive','application-x-archive':'archive',
         'application-x-compressed-tar':'archive','application-x-tar':'archive','application-x-7z-compressed':'archive',
         'application-vnd.oasis.opendocument.text':'write','application-msword':'write',
         'application-vnd.oasis.opendocument.spreadsheet':'sheet','text-csv':'sheet',
         'application-vnd.oasis.opendocument.presentation':'deck','text-plain':'notes','text-x-generic':'notes','image-x-generic':'gallery',
         'audio-x-generic':'music','video-x-generic':'videos','application-x-executable':'terminal'}
root.mkdir(parents=True,exist_ok=True)
index='[Icon Theme]\nName=DriftLark\nComment=Liquid Glass\nInherits=breeze-dark,hicolor\nDirectories='+','.join('scalable/'+name for name in groups)+'\n'
for group,context in groups.items():
    (root/'scalable'/group).mkdir(parents=True,exist_ok=True)
    index+=f'\n[scalable/{group}]\nSize=32\nType=Scalable\nMinSize=12\nMaxSize=512\nContext={context}\n'
(root/'index.theme').write_text(index)
def save(group,names,svg):
    for name in names.split():
        (root/'scalable'/group/(name+'.svg')).write_text(svg)
for group,mapping in [('apps',aliases),('places',folders)]:
    for key,names in mapping.items():
        save(group,names,glyph_svg(key))
for name,key in special.items():
    badge=symbol_svg(key,False).split('>',1)[1].split('</svg>')[0]
    save('places',name,glyph_svg('files').replace('</svg>',f'<g transform="translate(21 24) scale(.92)">{badge}</g></svg>'))
for name,key in formats.items():
    save('mimetypes',name,symbol_svg(key,False) if key in SYMBOLS else glyph_svg(key))
for key in SYMBOLS:
    save('status' if key.startswith(('network','audio','battery','microphone')) else 'actions',key,symbol_svg(key,False))
for key in ('edit-copy','edit-paste','list-add','list-remove','edit-find','document-save'):
    save('actions',key+'-symbolic',symbol_svg(key,False))
for name,key in actions.items():
    save('actions',name,symbol_svg(key,False))

# Xcursor stores several physical sizes and a hotspot for each.
theme=root.parent/'DriftLarkCursor'
cursors=theme/'cursors'
cursors.mkdir(parents=True,exist_ok=True)
(theme/'index.theme').write_text('[Icon Theme]\nName=DriftLark Cursor\nInherits=breeze_cursors\n')
shapes=[
 ('left_ptr default arrow top_left_arrow left-arrow',4,3,'M4 3L25 17.5L15.6 18.3L10 27Z'),
 ('hand2 pointer pointing_hand hand1',12,4,'M10 15V6Q12 2 14 6V13Q16 10 18 13Q21 11 22 15Q26 13 26 18L24 27H12L5 17Q4 12 10 15Z'),
 ('xterm text ibeam',16,16,'M10 4H22V7H18V25H22V28H10V25H14V7H10Z'),
 ('crosshair cross',16,16,'M14 4H18V14H28V18H18V28H14V18H4V14H14Z'),
 ('sb_h_double_arrow ew-resize size_hor col-resize',16,16,'M3 16L11 9V14H21V9L29 16L21 23V18H11V23Z'),
 ('sb_v_double_arrow ns-resize size_ver row-resize',16,16,'M16 3L23 11H18V21H23L16 29L9 21H14V11H9Z')]
with tempfile.TemporaryDirectory() as work:
    for names,x,y,path in shapes:
        name,*links=names.split()
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><defs><linearGradient id="g" x2="0%" y2="100%"><stop stop-color="#ffffff"/><stop offset="1" stop-color="#58defa"/></linearGradient></defs><path d="{path}" fill="url(#g)" stroke="#081832" stroke-linejoin="round" stroke-width="1.7"/></svg>'
        conf=''
        for size in (24,32,40,48,64,96):
            subprocess.run(['rsvg-convert','-w',str(size),'-h',str(size),'-o',str(size)+'.png'],
                           input=svg.encode(),cwd=work,check=True)
            conf+=f'{size} {round(x*size/32)} {round(y*size/32)} {size}.png\n'
        subprocess.run(['xcursorgen','-',str((cursors/name).resolve())],cwd=work,input=conf.encode(),check=True)
        for link in links:
            (cursors/link).symlink_to(name)
