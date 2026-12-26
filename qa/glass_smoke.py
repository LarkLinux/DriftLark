"""Run on a real Driftlark desktop via dev/host or with QT_QPA_PLATFORM=offscreen."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from PyQt6.QtWidgets import QInputDialog
from files import Files
from appearance import Settings

def run():
    with tempfile.TemporaryDirectory(prefix='drift-ui-') as work:
        root=Path(work)
        view=Files()
        view.open(root)
        with patch.object(QInputDialog,'getText',return_value=('Test',True)):
            view.mkdir()
        assert (root/'Test').is_dir()
        view.items.setCurrentRow(0)
        with patch.object(QInputDialog,'getText',return_value=('Renamed',True)):
            view.rename()
        assert (root/'Renamed').is_dir() and view.items.count()==1
        view.query.setText('unrelated')
        assert view.items.item(0).isHidden()
        view.open(root/'Renamed')
        view.go(-1)
        assert view.folder==root
        view.switch()
        assert not view.grid
        view.deleteLater()
        print('QA directory operations passed')
    settings=Settings()
    for w,h in [(640,480),(820,555),(1024,640),(1150,700)]:
        settings.resize(w,h)
        settings.layout().activate()
        print('QA settings',w,h,settings.minimumSizeHint())
    settings.deleteLater()
    print('QA done')

if __name__=='__main__':
    from style import QApplication,update_style
    app=QApplication([])
    update_style()
    run()
