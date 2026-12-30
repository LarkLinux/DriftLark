"""Exercise the native wizard with a synthetic inventory. No block devices or elevation."""
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer/larkinstall"))
import main as wizard


def run():
    app = wizard.QApplication([])
    app.setStyle("Fusion")
    wizard.ui.update_style()
    w = wizard.Installer()
    w.show()
    w.uk = False
    w.translate()
    assert w.locale=="uk_UA.UTF-8"
    w.translate()
    assert w.locale=="en_US.UTF-8"
    disk = {"path": "/dev/test", "model": "Test", "bytes": 128 * wizard.plan.GIB,
            "confirmation": "a" * 64, "partitions": []}
    data = json.dumps({"ok": True, "disks": [disk]})

    def check(index):
        assert w.index == index
        for width, height in [(640, 480), (768, 540), (1024, 640), (1440, 800)]:
            w.resize(width, height)
            app.processEvents()
            assert w.viewport.horizontalScrollBar().maximum() == 0, (index, width, w.viewport.widget().minimumSizeHint())
            assert w.next.isVisible()
            assert not any("calamares" in x.text().lower() for x in
                           w.findChildren(wizard.ui.QPushButton) + w.findChildren(wizard.QLabel))
            assert w.rect().contains(w.next.geometry())

    for uk in (False, True):
        w.uk = uk
        w.render()
        check(0)
        w.next.click()
        check(1)
        w.country_box.setCurrentIndex(w.country_box.findData("UA"))
        assert w.zone == "Europe/Kyiv"
        w.next.click()
        check(2)
        w.keyboard_box.setCurrentIndex(w.keyboard_box.findData("ua"))
        assert w.keyboard == "ua"
        with patch.object(w.process, "start") as start:
            w.next.click()
            start.assert_called_once_with(wizard.HELPER, ["list"])
            assert w.busy and not w.next.isEnabled()
            w.complete(b'{"ok":false,"code":"uefi_required"}', False)
            assert not w.busy and w.error == "uefi_required"
            w.scan()
            w.complete(data)
            check(3)
            assert not w.next.isEnabled()
            w.choices[0].click()
            w.next.click()
            check(4)
            switch = next(b for b in w.findChildren(wizard.Switch) if b.isVisible())
            before = w.encrypted
            switch.click()
            assert w.encrypted != before
            w.next.click()
            check(5)
            assert not w.next.isEnabled()
            for key, text in dict(name="Test User", login="testperson", host="drift-pc",
                                  password="ExampleOnly8", repeat="Mismatch").items():
                w.fields[key].setText(text)
            assert not w.next.isEnabled()
            w.fields["repeat"].setText("ExampleOnly8")
            assert w.next.isEnabled()
            previous = w.fields["password"]
            w.next.click()
            assert not previous.text() and not w.fields
            w.complete(data)
            check(6)
            w.next.click()
            result = json.loads(app.clipboard().text())
            assert "ExampleOnly8" not in app.clipboard().text()
            assert result["timeZone"]=="Europe/Kyiv" and result["keyboard"]==["ua","us"]
            assert result["account"]["username"]=="testperson"
            assert result["previewOnly"] and "confirmation" not in result
            assert bool(result["partitions"][-1]["encryption"]) == w.encrypted
            w.back.click()
            assert not w.next.isEnabled() and w.fields["login"].text()=="testperson"
            for field in ("password", "repeat"):
                w.fields[field].setText("AnotherSample")
            w.next.click()
            w.complete(data.replace("a"*64, "b"*64))
            assert w.error == "disk_changed_or_in_use"
            assert w.selected is None and w.result is None and not w.next.isEnabled()
            w.go(0)
    from PyQt6.QtWidgets import QDialogButtonBox, QLineEdit
    from unittest.mock import Mock
    w.live = True
    w.index = wizard.REVIEW
    w.selected = disk
    w.encrypted = True
    w.secret = ("SampleOnly123", "SampleOnly123")
    w.result = wizard.plan.review(disk, [disk], True) | w.settings_plan()
    w.worker = Mock()
    w.worker.canReadLine.return_value = False
    w.worker.readAllStandardError.return_value = b""
    w.render()
    def check_modal(dialog):
        key, repeat, erase = dialog.findChildren(QLineEdit)
        buttons = dialog.findChild(QDialogButtonBox)
        confirm = next(b for b in buttons.buttons() if buttons.buttonRole(b)==QDialogButtonBox.ButtonRole.AcceptRole)
        assert not confirm.isEnabled()
        erase.setText("/dev/test2")
        key.setText("ExampleOnly123")
        repeat.setText("ExampleOnly123")
        assert not confirm.isEnabled()
        erase.setText("/dev/test")
        assert confirm.isEnabled()
        repeat.clear()
        assert not confirm.isEnabled()
        repeat.setText("ExampleOnly123")
        return True
    with patch("deployment.QDialog.exec", return_value=False):
        w.next.click()
        w.worker.start.assert_not_called()
    with patch("deployment.QDialog.exec", new=check_modal):
        w.next.click()
    assert w.busy and w.writing and w.secret is None
    assert not w.close()
    assert "SampleOnly123" not in str(w.worker.start.call_args)
    assert json.loads(w.worker.write.call_args.args[0])["erase"] == disk["path"]
    for step in ("check","partition","format","copy"):
        w.phase = step
        w.show_phase()
    assert w.bar.property("targetStep")==4 and w.log_view.blockCount()==5
    from PyQt6.QtTest import QTest
    QTest.qWait(260)
    assert w.bar.value()==400
    assert "SampleOnly123" not in w.log_view.toPlainText()
    w.phase = "done"
    w.completed(0,wizard.QProcess.ExitStatus.NormalExit)
    assert w.outcome and not w.busy
    w.close()
    print("LarkInstall preview checks passed")


if __name__ == "__main__":
    run()
