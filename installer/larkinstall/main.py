"""LarkInstall Live wizard. Live deployment with an offline preview."""
import json
import sys
from pathlib import Path

from PyQt6.QtCore import QProcess, QTimer, Qt, QLocale
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QApplication, QWidget, QFrame, QLabel
import plan

HERE = Path(__file__).resolve().parent
GLASS = HERE.parent / "glass"
if not GLASS.is_dir():
    GLASS = HERE.parents[1] / "desktop/defaults/usr/share/driftlark/glass"
sys.path.insert(0, str(GLASS))
import style as ui
from appearance import Switch
from pages import SetupPages
from deployment import Deployment

START, REGION, KEYBOARD, DISK, LAYOUT, ACCOUNT, REVIEW = range(7)

HELPER = "/usr/bin/driftlark-installer-disks"
LOGO = Path("/usr/share/pixmaps/driftlark.png")
if not LOGO.exists():
    LOGO = HERE.parents[1] / "artwork/driftlark.png"


def memory():
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return 0


def gib(size):
    return f"{size / plan.GIB:.1f} GiB"


class Installer(Deployment, SetupPages, ui.Window):
    def __init__(self):
        super().__init__("LarkInstall", QIcon(str(LOGO)))
        self.uk = QLocale().name().startswith("uk")
        self.uefi = Path("/sys/firmware/efi").is_dir()
        self.index = START
        self.setup_deployment()
        self.setup_defaults()
        self.disks = []
        self.selected = self.result = None
        self.encrypted = False
        self.manual = None
        self.error = ""
        self.ram = memory()
        self.busy = False
        self.process = QProcess(self)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.failed)
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.process.kill)
        self.side.setStyleSheet("QPushButton:disabled {color:" + ("#46617d" if ui.light else "#a6b7d3") + "}")
        self.nav.addSpacing(8)
        self.steps = []
        for i in range(REVIEW + 1):
            b = ui.btn("", lambda step=i: self.go(step))
            b.setCheckable(True)
            self.nav.addWidget(b)
            self.steps.append(b)
        self.nav.addStretch()
        self.mode = ui.label("", 13, True)
        self.tools.addWidget(self.mode, 1)
        self.language = ui.btn("", self.translate)
        self.tools.addWidget(self.language)
        self.title = ui.label("", 26, True)
        self.title.setWordWrap(True)
        self.body.addWidget(self.title)
        inner = QWidget()
        self.content = ui.box(inner, m=(0, 4, 8, 4), g=12)
        self.viewport = ui.scroll(inner)
        self.body.addWidget(self.viewport, 1)
        footer = ui.box(h=True)
        self.body.addLayout(footer)
        self.back = ui.btn("", lambda: self.go(self.index - 1))
        self.next = ui.btn("", self.advance)
        self.next.setObjectName("primary")
        self.next.setStyleSheet(f"""
            QPushButton#primary {{background:{ui.accent};color:#041628;font-weight:600;
                border-radius:17px;padding:9px 18px}}
            QPushButton#primary:disabled {{background:#374b68;color:#bccbe0}}
            QPushButton#primary:focus {{border:2px solid #ffffff}}
            QPushButton#primary:pressed {{background:#86caff}}
        """)
        footer.addWidget(self.back)
        footer.addStretch()
        footer.addWidget(self.next)
        self.render()
        self.next.setFocus()

    def t(self, uk, en):
        return uk if self.uk else en

    def translate(self):
        if self.busy:
            return
        self.uk = not self.uk
        self.locale = "uk_UA.UTF-8" if self.uk else "en_US.UTF-8"
        if self.result is not None:
            self.result["locale"] = self.locale
        self.render()

    def text(self, value, size=15, strong=False):
        item = ui.label(value, size, strong)
        item.setTextFormat(Qt.TextFormat.PlainText)
        item.setWordWrap(True)
        self.content.addWidget(item)
        return item

    def row(self, key, value):
        panel = QFrame()
        panel.setObjectName("notice")
        line = ui.box(panel, True, (16, 12, 16, 12))
        for text, bold in [(key, True), (value, False)]:
            item = ui.label(text, 14, bold)
            item.setTextFormat(Qt.TextFormat.PlainText)
            item.setWordWrap(True)
            if not bold:
                item.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            line.addWidget(item, 1)
        self.content.addWidget(panel)
        return item

    def go(self, index):
        if index == self.index:
            self.steps[index].setChecked(True)
        if not self.busy and 0 <= index < self.index:
            self.secret = None
            self.result = None
            self.index = index
            self.render()

    def advance(self):
        if self.busy or not self.next.isEnabled():
            return
        if self.outcome is not None:
            self.close()
            return
        if self.index == KEYBOARD:
            self.index = DISK
            self.scan()
        elif self.index == ACCOUNT:
            if self.validate_account():
                if self.live:
                    self.secret = tuple(self.fields[k].text() for k in ("password","repeat"))
                self.scan()
        elif self.index == REVIEW:
            if self.live:
                self.confirm_install()
            elif self.result:
                QApplication.clipboard().setText(json.dumps(self.result, indent=2, ensure_ascii=False))
                self.next.setText(self.t("Скопійовано", "Copied"))
        else:
            self.index += 1
            self.render()

    def scan(self):
        if self.busy:
            return
        self.busy = True
        self.error = ""
        self.result = None
        self.disks = []
        if self.index == DISK:
            self.selected = None
        self.render()
        self.timeout.start(45000)
        self.process.start(HELPER, ["list"])

    def failed(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.complete(b"{}")

    def finished(self, code, status):
        data = bytes(self.process.readAllStandardOutput())
        if status != QProcess.ExitStatus.NormalExit or code not in (0, 1):
            data = b"{}"
        self.complete(data, code == 0)

    def complete(self, data, success=True):
        self.timeout.stop()
        self.busy = False
        self.error = ""
        try:
            self.disks = plan.inventory(data)
            if not success:
                raise ValueError("inventory_unavailable")
            if self.index == ACCOUNT:
                self.result = plan.review(self.selected, self.disks, self.encrypted, self.manual)
                self.result.update(self.settings_plan())
                self.index = REVIEW
        except (TypeError, KeyError, ValueError) as exc:
            self.index = DISK
            self.selected = self.result = None
            self.disks = []
            self.secret = None
            self.error = str(exc)
        self.render()

    def closeEvent(self, event):
        if self.writing:
            event.ignore()
            return
        self.secret = None
        self.clear_form()
        if self.busy:
            self.process.kill()
        super().closeEvent(event)

    def render(self):
        t = self.t
        self.clear_form()
        names = (t("Початок","Start"), t("Регіон","Region"), t("Клавіатура","Keyboard"),
                 t("Диск","Disk"), t("Розділи","Layout"), t("Користувач","Account"), t("Перевірка","Review"))
        for i, b in enumerate(self.steps):
            b.setText(f"  {i+1}    {names[i]}")
            b.setChecked(i == self.index)
            b.setEnabled(i <= self.index and not self.busy)
        for b, tip in zip(self.side.findChildren(ui.WindowAction),
                          (t("Закрити","Close"), t("Згорнути","Minimize"), t("Розгорнути","Maximize"))):
            b.setToolTip(tip)
            b.setAccessibleName(tip)
        self.language.setText("English" if self.uk else "Українська")
        self.language.setEnabled(not self.busy)
        self.mode.setText(t("Встановлення UEFI","UEFI installation") if self.live else t("Без запису на диск", "Read-only preview"))
        self.back.setText(t("Назад", "Back"))
        self.back.setVisible(self.index > 0)
        self.back.setEnabled(not self.busy)
        actions = {KEYBOARD: t("Знайти диски", "Find disks"), ACCOUNT: t("Перевірити план", "Review plan"),
                   REVIEW: t("Копіювати план", "Copy plan")}
        if self.live:
            actions[REVIEW] = t("Встановити…", "Install…")
        self.next.setText(actions.get(self.index, t("Далі","Next")))
        self.next.setEnabled(not self.busy and (self.index != DISK or self.selected is not None))
        ui.clear(self.content)
        self.viewport.verticalScrollBar().setValue(0)
        if self.writing or self.outcome is not None:
            self.deployment_page()
            return
        self.title.setText((t("Встановлення DriftLark", "Install DriftLark"), t("Мова й регіон","Language and region"),
                            t("Розкладка клавіатури","Keyboard layout"), t("Виберіть диск", "Choose a disk"),
                            t("Розмітка GPT", "GPT layout"), t("Обліковий запис","User account"),
                            t("План встановлення", "Installation plan"))[self.index])
        if self.busy:
            self.text(t("Перевіряємо диски…", "Checking disks…"))
        else:
            pages = (self.welcome, self.region_page, self.keyboard_page, self.choose,
                     self.layout_page, self.account_page, self.layout_page)
            pages[self.index]()
        self.content.addStretch()

    def welcome(self):
        t = self.t
        logo = QLabel()
        logo.setPixmap(QPixmap(str(LOGO)).scaled(108,108,Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation))
        banner = ui.box(h=True, g=18)
        banner.addWidget(logo)
        intro = ui.label(t("Виберіть мову, диск і обліковий запис. Запис почнеться лише після підтвердження.",
                           "Choose a language, disk and account. Writing starts only after confirmation."),16)
        intro.setWordWrap(True)
        banner.addWidget(intro,1)
        self.content.addLayout(banner)
        self.row(t("Завантаження", "Firmware"), "UEFI" if self.uefi
                 else t("Потрібен UEFI", "UEFI required"))
        self.row(t("Оперативна пам’ять", "Memory"), gib(self.ram) if self.ram else "—")
        self.row(t("Мінімальний обсяг диска", "Minimum disk size"), gib(plan.MIN_DISK))
        if self.ram < plan.MIN_RAM:
            self.text(t("Потрібно щонайменше 3,5 GiB доступної системі пам’яті.",
                        "The system needs at least 3.5 GiB of usable RAM."))
        self.text(t("Перед встановленням збережіть потрібні файли на іншому диску.",
                    "Back up important files on another disk before installing."), 14)

    def choose(self):
        t = self.t
        errors = {
            "live_medium_unidentified": t("Не вдалося визначити Live-носій. Перезапустіть Live-сесію.",
                                         "Cannot identify the Live medium. Restart the Live session."),
            "uefi_required": t("Перезавантажте комп’ютер у режимі UEFI.", "Restart in UEFI mode."),
            "disk_changed_or_in_use": t("Диск змінився або зайнятий. Оновіть список і виберіть його заново.",
                                        "The disk changed or is busy. Refresh and select it again."),
        }
        if self.error:
            self.text(errors.get(self.error, t("Не вдалося прочитати список дисків.", "Unable to read disk list.")), 16, True)
        elif not self.disks:
            self.text(t("Немає придатних дисків.", "No eligible disks found."), 16, True)
        self.text(t("Показано вільні для розмітки диски від 64 GiB. Live-носій і зайняті диски приховано.",
                    "Only available disks of 64 GiB or more are shown. The Live medium and busy disks are excluded."), 14)
        self.choices = []
        for disk in self.disks:
            name = disk["model"] or disk["path"]
            button = ui.btn("", lambda d=disk: self.select(d))
            button.setCheckable(True)
            button.setChecked(self.selected == disk)
            button.setProperty("chip", True)
            button.setMinimumHeight(70)
            button.setToolTip(name)
            short = button.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, 215)
            button.setText(short.replace("&","&&") + chr(10) + disk["path"] + "   ·   " + gib(disk["bytes"]))
            self.content.addWidget(button)
            self.choices.append(button)
        self.content.addWidget(ui.btn(t("Оновити список", "Refresh disks"), self.scan))

    def select(self, disk):
        if self.selected != disk:
            self.manual = None
        self.selected = disk
        for button, candidate in zip(self.choices, self.disks):
            button.setChecked(candidate == disk)
        self.next.setEnabled(True)

    def change_layout(self, mode):
        self.encrypted = False
        if mode == "existing":
            self.manual = dict.fromkeys(plan.MOUNTS, "")
        elif mode == "sizes":
            self.manual = [1024, 2048, self.selected["bytes"]//plan.MIB - 3074]
        else:
            self.manual = None
        self.render()

    def manual_page(self, disk):
        from PyQt6.QtWidgets import QSpinBox
        t = self.t
        def update(mount=None, value=None):
            if mount is not None:
                self.manual[mount] = value
            try:
                plan.review(disk, self.disks, False, self.manual)
                message = t("Перевірте вибрані розділи.", "Review the selected partitions.")
                if isinstance(self.manual, list):
                    free = disk["bytes"]//plan.MIB - 2 - sum(self.manual)
                    message = t("Нерозмічено", "Unallocated") + f" · {free} MiB"
                valid = True
            except ValueError:
                valid = False
                message = (t("Сума розмірів перевищує місткість диска.", "Sizes exceed disk capacity.")
                           if isinstance(self.manual, list) else
                           t("Виберіть три різні розділи GPT. Потрібні один EFI та два Linux.",
                             "Select three different GPT partitions. You need one EFI and two Linux partitions."))
            feedback.setText(message)
            self.next.setEnabled(valid)

        for index, mount in enumerate(plan.MOUNTS):
            minimum = plan.MINIMUM[index]
            title = f"{mount}  ·  {'FAT32' if index == 0 else 'ext4'}  ·  ≥ {minimum} MiB"
            if isinstance(self.manual, list):
                line = ui.box(h=True)
                caption = ui.label(title)
                caption.setWordWrap(True)
                line.addWidget(caption, 1)
                size = QSpinBox()
                size.setAccessibleName(title)
                size.setRange(minimum, min(2147483647, disk["bytes"]//plan.MIB))
                size.setSuffix(" MiB")
                size.setValue(self.manual[index])
                size.setStyleSheet("QSpinBox {padding:7px;border:1px solid #637d9a;border-radius:9px}")
                size.valueChanged.connect(lambda v,k=index: update(k,v))
                line.addWidget(size)
                self.content.addLayout(line)
            else:
                choices = {"": t("Виберіть розділ", "Select partition")}
                for part in disk["partitions"]:
                    if ((part.get("type") or "").lower() == (plan.EFI if index == 0 else plan.LINUX)
                            and part["bytes"] >= minimum*plan.MIB):
                        choices[part["path"]] = f'{part["path"]} · {gib(part["bytes"])} · {part.get("filesystem") or "—"}'
                self.dropdown(title, choices, self.manual[mount], lambda v,k=mount: update(k,v))
        feedback = self.text("", 14, True)
        update()

    def layout_page(self):
        t = self.t
        disk = self.selected
        self.text(f'{disk["model"]}   ·   {disk["path"]}   ·   {gib(disk["bytes"])}', 16, True)
        existing = isinstance(self.manual, dict)
        if self.index == LAYOUT:
            self.dropdown(t("Спосіб встановлення", "Installation method"), {
                "auto": t("Автоматично · стерти диск", "Automatic · erase disk"),
                "sizes": t("Вручну · нова GPT, стерти диск", "Manual · new GPT, erase disk"),
                "existing": t("Вручну · наявні розділи GPT", "Manual · existing GPT partitions")},
                "existing" if existing else "sizes" if self.manual is not None else "auto", self.change_layout)
        if existing:
            self.text(t("Вибрані розділи буде відформатовано. Не вибирайте спільний EFI іншої ОС.",
                        "Selected partitions will be formatted. Do not select another system’s shared EFI partition."), 15, True)
        else:
            self.text(t("Ця схема замінює всі розділи диска. Збережіть важливі файли на іншому носії.",
                    "This layout replaces all partitions on the disk. Back up important files elsewhere."), 15, True)
        if self.index == LAYOUT:
            if self.manual is not None:
                self.manual_page(disk)
                return
            line = ui.box(h=True)
            caption = t("Шифрувати системний розділ", "Encrypt system partition")
            text = ui.label(caption, 14)
            text.setWordWrap(True)
            line.addWidget(text, 1)
            line.addWidget(Switch(caption, self.encrypted, self.toggle_encryption))
            self.content.addLayout(line)
        preview = self.result or plan.review(disk, self.disks, self.encrypted)
        for part in preview["partitions"]:
            size = gib(part["sizeMiB"] * plan.MIB)
            if existing:
                self.row(part["mount"], part["path"] + " · " + part["fs"] + " · " + size)
            elif part["mount"] == "/":
                self.root_size = size
                self.root_fs = self.row("/", self.root_description())
            else:
                self.row(part["mount"], part["fs"] + "   ·   " + size)
        if self.index == REVIEW:
            settings = self.result
            user = settings["account"]
            self.row(t("Мова й регіон","Language and region"), settings["locale"] + " · " + settings["territory"])
            self.row(t("Часовий пояс","Time zone"), settings["timeZone"])
            self.row(t("Клавіатура","Keyboard"), " + ".join(settings["keyboard"]).upper())
            self.row(t("Адміністратор","Administrator"), user["fullName"] + " · " + user["username"])
            self.row(t("Назва комп’ютера","Computer name"), user["hostname"])
            if user["autologin"]:
                self.row(t("Автоматичний вхід","Automatic sign-in"), user["username"])
            if self.live and not existing:
                self.text(t("Перевірте диск. Після підтвердження всі його розділи буде стерто.",
                            "Check the disk. Confirmation will erase every partition on it."), 15, True)
            elif not self.live:
                self.text(t("Копія містить ім’я, логін і назву комп’ютера. Пароль не копіюється.",
                            "The copy includes your name, username and computer name. It excludes the password."))
                self.text(t("Диск повторно перевірено. План можна скопіювати як JSON. План не застосовується автоматично.",
                            "Disk rechecked. Copy the plan as JSON for reference. The plan is not applied automatically."))
        if disk["partitions"]:
            self.text(t("Поточні розділи", "Current partitions"), 15, True)
            for part in disk["partitions"]:
                self.row(part["path"], (part.get("filesystem") or "—") + "   ·   " + gib(part["bytes"]))

    def root_description(self):
        return ("LUKS2 · ext4" if self.encrypted else "ext4") + "   ·   " + self.root_size

    def toggle_encryption(self, checked):
        self.encrypted = checked
        self.root_fs.setText(self.root_description())


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    ui.update_style()
    window = Installer()
    window.present()
    sys.exit(app.exec())
