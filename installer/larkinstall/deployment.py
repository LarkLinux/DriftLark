"""Confirmation, progress and completion for the native installer."""
import json
import re
from pathlib import Path
from PyQt6.QtCore import QProcess, Qt
from PyQt6.QtWidgets import QDialog, QLineEdit, QProgressBar, QVBoxLayout, QLabel, QDialogButtonBox

APPLY = "/usr/lib/driftlark/larkinstall-apply"


class Deployment:
    def setup_deployment(self):
        self.live = (Path(APPLY).is_file() and Path("/proc/cmdline").exists()
                     and "boot=live" in Path("/proc/cmdline").read_text().split())
        self.secret = None
        self.writing = False
        self.outcome = None
        self.worker = QProcess(self)
        self.worker.readyReadStandardOutput.connect(self.progress)
        self.worker.readyReadStandardError.connect(self.diagnostics)
        self.worker.finished.connect(self.completed)
        self.worker.errorOccurred.connect(self.launch_error)

    def confirm_install(self):
        if self.writing or not self.live or not self.secret:
            return
        t = self.t
        disk = self.selected
        import style as ui
        dialog = QDialog(self, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        dialog.setObjectName("diskConfirm")
        dialog.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        base, ink = ("#edf5ff","#112542") if ui.light else ("#10213d","#f2f7ff")
        dialog.setStyleSheet(f"""
            QDialog#diskConfirm {{background-color:{base};border:1px solid #6987aa}}
            QLabel {{color:{ink}}}
            QLineEdit {{padding:8px 12px;border-radius:10px;border:1px solid #8199b7}}
            QLineEdit:focus {{border-color:{ui.accent}}}
            QPushButton#erase:enabled {{background:#a62741;color:white}}
            QPushButton#erase:hover:enabled {{background:#bd304d}}
        """)
        existing = not self.result["replacesEntireDisk"]
        dialog.setWindowTitle(t("Форматувати розділи?", "Format partitions?") if existing else t("Стерти диск?", "Erase disk?"))
        dialog.setFixedWidth(min(476,self.width()-24))
        form = QVBoxLayout(dialog)
        form.setContentsMargins(22, 20, 22, 20)
        form.setSpacing(10)
        form.addWidget(ui.label(dialog.windowTitle(),21,True))
        def note(text):
            label = QLabel(text)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            form.addWidget(label)
        if existing:
            note(t("Усі дані на цих розділах буде стерто.", "All data on these partitions will be erased."))
            note("\n".join(f'{p["path"]} → {p["mount"]} · {p["fs"]}' for p in self.result["partitions"]))
        else:
            note(t("Усі дані на цьому диску буде втрачено. Скасувати дію після початку запису неможливо.",
               "All data on this disk will be lost. You cannot undo the operation once writing starts."))
        note(f"{disk['model']}  ·  {disk['bytes']/2**30:.1f} GiB" + (f"  ·  {disk['serialSuffix']}" if disk.get('serialSuffix') else ''))
        keys = []
        if self.encrypted:
            note(t("Пароль LUKS2 потрібен під час кожного запуску. Введіть від 12 до 128 символів у розкладці US без пробілів.",
                   "You need this LUKS2 passphrase at every boot. Use 12–128 printable US keyboard characters without spaces."))
            for caption in (t("Пароль диска", "Disk passphrase"), t("Повторіть пароль диска", "Repeat passphrase")):
                edit = QLineEdit()
                edit.setAccessibleName(caption)
                edit.setPlaceholderText(caption)
                edit.setEchoMode(QLineEdit.EchoMode.Password)
                edit.setMaxLength(128)
                keys.append(edit)
                form.addWidget(edit)
        phrase = ("FORMAT " if existing else "") + disk["path"]
        note(t("Для підтвердження введіть ", "To confirm, type ") + phrase)
        erase = QLineEdit()
        erase.setAccessibleName(phrase)
        form.addWidget(erase)
        buttons = QDialogButtonBox()
        cancel = buttons.addButton(t("Скасувати","Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        cancel.setDefault(True)
        confirm = buttons.addButton(t("Стерти й установити","Erase and install"), QDialogButtonBox.ButtonRole.AcceptRole)
        confirm.setObjectName("erase")
        confirm.setAutoDefault(False)
        confirm.setEnabled(False)
        def ready():
            valid = not keys or (keys[0].text() == keys[1].text() and re.fullmatch(r"[!-~]{12,128}", keys[0].text()))
            confirm.setEnabled(erase.text() == phrase and bool(valid))
        for edit in [erase, *keys]:
            edit.textChanged.connect(ready)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addWidget(buttons)
        approved = dialog.exec() and confirm.isEnabled()
        if approved:
            request = dict(disk=disk, erase=erase.text(), settings=self.settings_plan(),
                           password=self.secret[0], repeat=self.secret[1], encrypted=self.encrypted,
                           key=keys[0].text() if keys else "", keyRepeat=keys[1].text() if keys else "")
            if self.manual is not None:
                request["manual"] = self.manual
        for edit in keys:
            edit.clear()
        dialog.deleteLater()
        if not approved:
            return
        self.secret = None
        self.busy = self.writing = True
        self.stage_log = []
        self.phase = "authorize"
        self.errors = ""
        self.render()
        self.worker.start("/usr/bin/pkexec", ["--disable-internal-agent", APPLY])
        self.worker.write(json.dumps(request).encode())
        self.worker.closeWriteChannel()

    def progress(self):
        while self.worker.canReadLine():
            self.phase = bytes(self.worker.readLine()).decode(errors="replace").strip()
            self.show_phase()

    def show_phase(self):
        t = self.t
        phases = {
            "authorize": t("Очікуємо дозволу…", "Waiting for authorization…"),
            "check": t("Перевіряємо диск і джерело…", "Checking disk and source…"),
            "partition": t("Створюємо розділи…", "Creating partitions…"),
            "format": t("Готуємо файлові системи…", "Preparing filesystems…"),
            "copy": t("Копіюємо систему…", "Copying the system…"),
            "account": t("Створюємо обліковий запис…", "Creating account…"),
            "boot": t("Встановлюємо завантажувач UEFI…", "Installing the UEFI bootloader…"),
            "verify": t("Готуємо initramfs і перевіряємо GRUB…", "Preparing initramfs and checking GRUB…"),
            "done": t("Готово", "Done")}
        if self.phase not in phases:
            return
        from PyQt6.QtCore import QTime
        self.status_label.setText(phases[self.phase])
        import motion
        step=list(phases).index(self.phase)
        self.bar.setProperty("targetStep",step)
        motion.tween(self.bar,"phase",max(0,self.bar.value()),step*100,self.bar.setValue,"panel")
        if not self.stage_log or self.stage_log[-1][0]!=self.phase:
            self.stage_log.append((self.phase,QTime.currentTime().toString("HH:mm:ss")))
        self.log_view.setPlainText("\n".join(f"{stamp}    {phases[key]}" for key,stamp in self.stage_log))
        self.log_view.verticalScrollBar().setValue(self.log_view.verticalScrollBar().maximum())

    def diagnostics(self):
        self.errors = (self.errors + bytes(self.worker.readAllStandardError()).decode(errors="replace"))[-1600:]

    def launch_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.completed(-1, None)

    def completed(self, code, status):
        if not self.writing:
            return
        self.progress()
        self.diagnostics()
        self.busy = self.writing = False
        self.outcome = status == QProcess.ExitStatus.NormalExit and code == 0 and self.phase == "done"
        self.render()

    def deployment_page(self):
        t = self.t
        self.back.hide()
        self.language.setEnabled(False)
        for step in self.steps:
            step.setEnabled(False)
        self.next.setEnabled(not self.writing)
        self.next.setVisible(not self.writing)
        self.next.setText(t("Закрити","Close"))
        if self.writing:
            self.steps[-1].setText("  7    "+t("Встановлення","Installing"))
        self.mode.setText(self.selected["path"])
        if self.writing:
            self.title.setText(t("Встановлення DriftLark", "Installing DriftLark"))
            self.status_label = self.text("", 17, True)
            from PyQt6.QtWidgets import QPlainTextEdit
            self.bar = QProgressBar()
            self.bar.setRange(0,800)
            self.bar.setTextVisible(False)
            self.bar.setFixedHeight(9)
            self.bar.setStyleSheet("QProgressBar{border:0;border-radius:4px;background:#344966}"
                                   "QProgressBar::chunk{border-radius:4px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #507aff,stop:1 #27e3ff)}")
            self.content.addWidget(self.bar)
            self.log_view = QPlainTextEdit()
            self.log_view.setReadOnly(True)
            self.log_view.setAccessibleName(t("Журнал встановлення","Installation log"))
            self.log_view.setStyleSheet("background:#0c1930;color:#d4eeff;padding:10px;border:1px solid #4c6689;border-radius:12px")
            self.log_view.setMinimumHeight(138)
            self.content.addWidget(self.log_view)
            self.show_phase()
            self.text(t("Не вимикайте комп’ютер і не від’єднуйте носій.", "Keep the computer on and the installation media connected."))
        elif self.outcome:
            self.title.setText(t("DriftLark встановлено", "DriftLark installed"))
            self.text(t("Вимкніть комп’ютер, від’єднайте Live-носій і завантажтеся з установленого диска.",
                        "Shut down, disconnect the Live media and boot from the installed disk."))
        else:
            self.title.setText(t("Встановлення не завершено", "Installation did not complete"))
            self.text(t("Етап: ", "Stage: ") + self.phase)
            if self.phase not in ("authorize", "check"):
                self.text(t("Диск міг змінитися. Залишайтесь у Live-сеансі.", "The disk may have changed. Stay in the Live session."))
            self.text(self.errors.strip() or t("Перевірте дозвіл на встановлення.", "Check installation authorization."), 13)
        self.content.addStretch()
