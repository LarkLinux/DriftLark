"""Run with python3 -B in the installed Glass test session."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, '/usr/share/driftlark/glass')
from main import available_pins
from activity import match, track_title
from style import QApplication, DockButton, QIcon


def run():
    with tempfile.TemporaryDirectory() as work, patch.dict('os.environ', PATH=work), patch('main.pref') as prefs:
        prefs.value.return_value=[]
        assert available_pins()==[0,7,8]
        vlc=Path(work)/'vlc'
        vlc.touch(mode=0o755)
        assert available_pins()==[0,3,7,8]
        vlc.unlink()
        assert 3 not in available_pins()
    assert match(['org.driftlark.Terminal.desktop'])=='terminal'
    assert match(['firefox-esr'])=='web'
    assert match(['nonexistent']) is None
    assert track_title({'xesam:url':'file:///home/test/My%20audio.wav'},'vlc')=='My audio'
    assert track_title({'xesam:url':'https://example.org/private'},'vlc')=='VLC'
    app=QApplication([])
    button=DockButton(QIcon(),'Test',52,lambda:None)
    with patch('style.pref') as settings:
        settings.value.return_value=False
        button.indicate(True,True,True,True)
        assert button.pulse.isActive()
        button.indicate(True,True,False,True)
        assert not button.pulse.isActive()
        settings.value.return_value=True
        button.indicate(True,False,True,False)
        assert not button.pulse.isActive()
    print('Dock availability, identifiers, track names and motion passed')


if __name__=='__main__':
    run()
