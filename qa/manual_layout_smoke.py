"""Qt offscreen checks. Never call a privileged helper."""
import os
import sys
from pathlib import Path
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer/larkinstall"))
import main as wizard
from PyQt6.QtWidgets import QSpinBox
from PyQt6.QtCore import QPoint

app = wizard.QApplication([])
app.setStyle("Fusion")
wizard.ui.update_style()
w = wizard.Installer()
w.live = False
w.show()
disk = dict(path="/dev/test", model="Test", bytes=80*2**30, table="gpt", partitions=[
    dict(path=f"/dev/test{n}", type=kind, bytes=size*2**20, start=start*2048)
    for n,kind,size,start in [(1,wizard.plan.EFI,1024,1),(2,wizard.plan.LINUX,2048,1025),
                              (3,wizard.plan.LINUX,40960,3073)]])
w.selected = disk
w.disks = [disk]
def visible(kind):
    app.processEvents()
    return [x for x in w.findChildren(kind) if x.isVisible()]
for width,height in [(640,480),(768,540),(1024,640),(1440,800)]:
    w.resize(width,height)
    w.move(0,0)
    w.index = wizard.LAYOUT
    w.change_layout("auto")
    combo = visible(wizard.ui.Dropdown)[0]
    combo.setCurrentIndex(1)
    sizes = visible(QSpinBox)
    assert len(sizes)==3 and w.next.isEnabled()
    sizes[1].setValue(4096)
    assert not w.next.isEnabled()
    sizes[2].setValue(40960)
    assert w.next.isEnabled()
    visible(wizard.ui.Dropdown)[0].setCurrentIndex(2)
    assert not w.next.isEnabled()
    boxes = visible(wizard.ui.Dropdown)
    for box in boxes[1:]:
        box.setCurrentIndex(1)
    assert w.next.isEnabled()
    assert not w.viewport.horizontalScrollBar().maximum()
    boxes[2].setCurrentIndex(2)
    assert not w.next.isEnabled()
    w.index = wizard.REGION
    w.render()
    box = visible(wizard.ui.Dropdown)[0]
    box.showPopup()
    app.processEvents()
    assert box.view().window().geometry().top() >= box.mapToGlobal(QPoint(0,box.height())).y()
    box.hidePopup()
# Exercise the real confirmation flow, replacing only the privileged process.
from unittest.mock import Mock, patch
from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QLineEdit
import json
w.index = wizard.LAYOUT
w.change_layout("existing")
for box in visible(wizard.ui.Dropdown)[1:]:
    box.setCurrentIndex(1)
w.result = wizard.plan.review(disk, [disk], False, w.manual)
w.live = True
w.secret = ("example", "example")
w.worker = Mock()
w.settings_plan = lambda: {}
def approve(dialog):
    field = dialog.findChild(QLineEdit)
    buttons = dialog.findChild(QDialogButtonBox)
    accept = next(b for b in buttons.buttons() if buttons.buttonRole(b)==QDialogButtonBox.ButtonRole.AcceptRole)
    field.setText("/dev/test")
    assert not accept.isEnabled()
    field.setText("FORMAT /dev/test")
    assert accept.isEnabled()
    return 1
with patch.object(QDialog, "exec", approve):
    w.confirm_install()
request = json.loads(w.worker.write.call_args.args[0])
assert request["manual"] == {"/boot/efi": "/dev/test1", "/boot": "/dev/test2", "/": "/dev/test3"}
assert request["erase"] == "FORMAT /dev/test"
print("Manual and popup checks passed")
