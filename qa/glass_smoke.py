"""Run on a real Driftlark desktop via dev/host or with QT_QPA_PLATFORM=offscreen."""
import tempfile
from pathlib import Path
from unittest.mock import Mock,patch
import sys
from PyQt6.QtCore import QSettings
import style
import fileops
from PyQt6.QtWidgets import QPushButton,QApplication
from style import Sheet,QTimer
from files import Files
from appearance import Settings

def check_dock_edges():
    dock=style.Surface("Dock",26,True)
    dock.resize(245,64)
    image=dock.grab().toImage()
    assert dock.mask().isEmpty()
    assert image.pixelColor(0,0).alpha()==0
    scale=image.devicePixelRatio()
    for y in range(round(5*scale),round(18*scale)):
        if any(0<image.pixelColor(x,y).alpha()<255 for x in range(round(16*scale))):
            break
    else:
        raise AssertionError("Dock corner lost antialiasing")
    dock.deleteLater()

def run():
    check_dock_edges()
    with tempfile.TemporaryDirectory(prefix='drift-ui-') as work:
        root=Path(work)
        with patch.dict("os.environ",{"XDG_DATA_HOME":str(root)}):
            trash=fileops.local_trash()
            (trash/'files').mkdir(parents=True)
            (trash/'info').mkdir()
            source=trash/'files'/'note'
            source.touch()
            meta=trash/'info'/'note.trashinfo'
            from urllib.parse import quote
            original=str(root/'my note')
            meta.write_bytes(('[Trash Info]\nPath='+quote(original)+'\n').encode())
            rows=fileops.include_local([])
            assert rows==[('my note','local-trash:note',original)]
            assert len(fileops.include_local(rows))==1
            meta.write_bytes(b'[Trash Info]\nPath=../escape\n')
            assert fileops.include_local([])==[]
            import shutil
            shutil.rmtree(trash)
        view=Files()
        view.open(root)
        view.new_tab(root)
        view.close_tab(view.tabs.currentIndex())
        view.restore_tab()
        assert view.tabs.count()==2 and view.folder==root
        view.close_tab(view.tabs.currentIndex())
        view.show()
        QApplication.processEvents()
        assert view.empty.isVisible()
        with patch.object(Sheet,'file_name',return_value='notes.txt'):
            view.new_file()
            note=root/'notes.txt'
            assert note.read_bytes()==b''
            note.write_bytes(b'keep')
            view.new_file()
            assert note.read_bytes()==b'keep'
            note.unlink()
            view.reload()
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
        reopened=Files()
        assert not reopened.grid
        reopened.deleteLater()
        src=root/'Renamed'
        (src/'test.txt').write_text('data')
        assert fileops.search(root,'test')==[src/'test.txt']
        other=root/'file.txt'
        other.write_text('hello')
        dst=root/'target'
        dst.mkdir()
        view.new_tab(dst)
        assert view.folder==dst
        view.close_tab(view.tabs.currentIndex())
        assert view.folder==root
        with patch.dict(sys.modules,{'gi.repository':Mock()}):
            from integration import show_files
            show_files(view,[src.as_uri(),other.as_uri()],'ShowItems')
            assert len(view.selected())==2
            view.query.setText('Renamed')
            assert len(view.selected())==1
            view.query.clear()
            with patch('files.QDesktopServices.openUrl') as opened:
                show_files(view,[other.as_uri()])
                opened.assert_not_called()
        fileops.transfer([src,other],dst)
        assert (dst/'Renamed'/'test.txt').read_text()=='data'
        other.write_text('changed')
        for paths,target in [([other],dst),([src],src),([other,other],src)]:
            try:
                fileops.transfer(paths,target)
            except (FileExistsError,ValueError):
                pass
            else:
                raise AssertionError('unsafe transfer')
        assert (dst/'file.txt').read_text()=='hello'
        for key in ('mtime','type','name','size'):
            view.sort_by(key)
            assert view.items.count()==3
        vanished=root/'temporary'
        vanished.mkdir()
        view.open(vanished)
        vanished.rmdir()
        with patch('files.home',root):
            view.reload()
            assert view.folder==root
        view.deleteLater()
        print('QA directory operations passed')
    settings=Settings()
    settings.show()
    from PyQt6.QtTest import QTest
    if QApplication.platformName().startswith('wayland'):
        assert QTest.qWaitForWindowExposed(settings,3000)
        QTest.qWait(150)
    for w,h in [(640,480),(768,540),(819,549),(820,550),(1024,640),(1440,800),(640,480)]:
        settings.resize(w,h)
        QApplication.processEvents()
        settings.layout().activate()
        if QApplication.platformName().startswith('wayland'):
            QTest.qWait(100)
        assert settings.width()==w and settings.height()==h,(w,h,settings.size(),settings.minimumSizeHint())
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
    session=Mock()
    session.workspaces.return_value=(['one'],'one')
    repository=Mock()
    repository.Gio.AppInfo.get_all_for_type.return_value=[]
    def fixture(panel,args,done,fail,*extra):
        if args[0]=='gdbus':
            fail('org.freedesktop.DBus.Error.UnknownObject')
        elif args[0]=='pactl':
            done('54%' if args[1].startswith('get-') else '[{"name":"test","description":"Headphones"}]')
        elif args[0]=='kscreen-doctor':
            done('{"outputs":[{"name":"DP-1","enabled":true,"currentModeId":"1","modes":[{"id":1,"size":{"width":1920,"height":1080},"refreshRate":60}]}]}')
        elif args[0]=='nmcli':
            done('test:eth0')
        else:
            done('10')
    with patch.dict(sys.modules, {'session':session,'gi.repository':repository}), patch('devices.command',side_effect=fixture):
        import center
        with patch.object(center,'run'), patch('appearance.spawn') as launch:
            settings.desktop=Mock()
            settings.open_section('system')
            settings.open_section('keyboard')
            settings.go_back()
            assert settings.sections['system'].isChecked()
            for key,button in settings.sections.items():
                settings.open_section(key)
                QApplication.processEvents()
                assert button.isChecked() and settings.heading.text()==button.accessibleName()
                assert settings.stack.currentIndex()==int(key!='appearance')
                if key!='appearance':
                    page=settings.stack.currentWidget()
                    assert page.horizontalScrollBar().maximum()==0,(key,page.widget().minimumSizeHint())
                    if key=='pointer':
                        from PyQt6.QtWidgets import QLabel
                        assert any(w.isVisible() and style.tr_text('Mouse and touchpad settings are unavailable in this session.') in w.text() and 'UnknownObject' in w.toolTip()
                                   for w in page.findChildren(QLabel))
                    if key=='audio':
                        from PyQt6.QtWidgets import QComboBox,QSlider
                        assert len(page.findChildren(QComboBox))==2
                        assert [bar.value() for bar in page.findChildren(QSlider)]==[54,54]
            for text,key in [('гучність','audio'),('wifi','network'),('док','appearance')]:
                settings.search.setText(text)
                settings.open_first()
                assert settings.sections[key].isChecked()
            settings.search.setText(style.tr_text('Sound'))
            settings.open_first()
            assert settings.sections['audio'].isChecked() and not settings.search.text()
            launch.assert_not_called()
    settings.deleteLater()
    print('QA done')

if __name__=='__main__':
    from style import QApplication,update_style
    app=QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        store=QSettings(str(Path(tmp)/'glass.ini'),QSettings.Format.IniFormat)
        with patch('files.pref',store), patch('appearance.pref',store), patch.object(style,'pref',store):
            update_style()
            run()
            store.sync()
