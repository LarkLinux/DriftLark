"""Exercise native Qt tracks in an isolated settings directory."""
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"desktop/defaults/usr/share/driftlark/glass"))
from PyQt6.QtCore import QSettings
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
import style
import motion
from appearance import Settings, Switch


def run():
    app=QApplication([])
    app.setStyle("Fusion")
    with tempfile.TemporaryDirectory() as folder:
        prefs=QSettings(str(Path(folder)/"motion.ini"),QSettings.Format.IniFormat)
        motion.prefs=style.pref=prefs
        style.update_style()
        settings=Settings()
        settings.show()
        for width,height in ((1440,800),(1024,680),(768,540),(640,480)):
            settings.resize(width,height)
            QTest.qWait(60)
            assert not settings.options.horizontalScrollBar().maximum(),width
        switch=Switch("Test",False,lambda _:None)
        switch.show()
        switch.click()
        QTest.qWait(55)
        partial=switch.position
        assert 0<partial<1
        switch.click()
        assert switch.position==partial
        for i in range(101):
            switch.click()
        QTest.qWait(230)
        assert switch.position==1 and not switch._tracks
        for key,value in (("profile","Performance"),("reduced",True),("animations",False)):
            prefs.setValue(key,value)
            switch.click()
            assert switch.position==float(switch.isChecked()) and not switch._tracks
            prefs.remove(key)
        start=time.process_time()
        QTest.qWait(1000)
        print("Qt idle CPU seconds in 1 s:",round(time.process_time()-start,4))
        if Path("/proc/self/status").exists():
            print(next(x for x in Path("/proc/self/status").read_text().splitlines() if x.startswith("VmRSS")))
        settings.hide()
        switch.hide()
        print("PASS: compact layout, interruption, rapid toggles, disabled motion")


if __name__=="__main__":
    run()
