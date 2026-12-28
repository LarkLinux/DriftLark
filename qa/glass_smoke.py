"""Run on a real Driftlark desktop via dev/host or with QT_QPA_PLATFORM=offscreen."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from PyQt6.QtWidgets import QPushButton,QApplication
from style import Sheet,QTimer
from files import Files
from appearance import Settings

def run():
    with tempfile.TemporaryDirectory(prefix='drift-ui-') as work:
        root=Path(work)
        view=Files()
        view.open(root)
        view.show()
        QApplication.processEvents()
        assert view.empty.isVisible()
        assert len(view.findChildren(QPushButton,'windowAction'))==3
        buttons=view.findChildren(QPushButton,'windowAction')
        assert all(b.width()>=30 and b.height()>=30 for b in buttons)
        sheet=Sheet(view,'Test','Name','Create')
        for value in ('','..','a/b','   '):
            sheet.input.setText(value)
            assert not sheet.submit.isEnabled()
        sheet.input.setText('OK')
        assert sheet.submit.isEnabled()
        sheet.deleteLater()
        QTimer.singleShot(0,lambda:QApplication.activeModalWidget().reject())
        assert not Sheet.confirm_trash(view,'test')
        with patch.object(Sheet,'file_name',return_value='Test'):
            view.mkdir()
        assert (root/'Test').is_dir()
        view.items.setCurrentRow(0)
        with patch.object(Sheet,'file_name',return_value='Renamed'):
            view.rename()
        assert (root/'Renamed').is_dir() and view.items.count()==1
        view.query.setText('unrelated')
        assert view.items.item(0).isHidden() and view.empty.isVisible()
        view.query.clear()
        assert view.items.isVisible()
        view.address.setText('Renamed')
        view.navigate()
        assert view.folder==root/'Renamed'
        view.go(-1)
        view.open(root/'Renamed')
        view.go(-1)
        assert view.folder==root
        view.switch()
        assert not view.grid
        view.deleteLater()
        print('QA directory operations passed')
    settings=Settings()
    settings.show()
    for w,h in [(640,480),(768,540),(819,549),(820,550),(1024,640),(1440,800),(640,480)]:
        settings.resize(w,h)
        QApplication.processEvents()
        settings.layout().activate()
        assert settings.width()==w and settings.height()==h
        for pane in (settings.options,settings.sidebar_scroll):
            assert pane.horizontalScrollBar().maximum()==0, (w,h,pane.widget().minimumSizeHint())
        for controls in (settings.sections.values(),settings.themes.buttons(),settings.colors.buttons()):
            rects=[]
            for control in controls:
                rect=control.geometry()
                assert control.parentWidget().rect().contains(rect), (w,h,control.text(),rect)
                assert not any(rect.intersects(other) for other in rects)
                rects.append(rect)
        last=settings.sections['power']
        settings.sidebar_scroll.ensureWidgetVisible(last,0,0)
        assert settings.sidebar_scroll.viewport().rect().contains(
            last.mapTo(settings.sidebar_scroll.viewport(),last.rect().center()))
        print('QA settings',w,h,settings.minimumSizeHint())
    import sys
    from unittest.mock import Mock
    session=Mock()
    session.workspaces.return_value=(['one'],'one')
    with patch.dict(sys.modules, {'session':session}):
        import center
        with patch.object(center,'run'), patch('appearance.spawn') as launch:
            settings.desktop=Mock()
            for key,button in settings.sections.items():
                settings.open_section(key)
                QApplication.processEvents()
                assert button.isChecked() and settings.heading.text()==button.accessibleName()
                assert settings.stack.currentIndex()==int(key!='appearance')
            settings.search.setText('Звук')
            settings.open_first()
            assert settings.sections['audio'].isChecked() and not settings.search.text()
            launch.assert_not_called()
    settings.deleteLater()
    print('QA done')

if __name__=='__main__':
    from style import QApplication,update_style
    app=QApplication([])
    update_style()
    run()
