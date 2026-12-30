"""Regional settings and identity pages for the native preview wizard."""
from PyQt6.QtCore import QDateTime, QLocale, QTimeZone, QTimer, Qt
from PyQt6.QtWidgets import QComboBox, QLineEdit, QSizePolicy
import preferences as prefs
import style as ui


class SetupPages:
    def setup_defaults(self):
        self.zones = prefs.zones()
        self.layouts = prefs.keyboards()
        self.reserved = prefs.reserved_names()
        self.locale = "uk_UA.UTF-8" if self.uk else "en_US.UTF-8"
        self.country = "UA" if self.uk else "US"
        if self.country not in self.zones:
            self.country = "UTC"
        self.zone = self.zones[self.country][0]
        if "Europe/Kyiv" in self.zones[self.country]:
            self.zone = "Europe/Kyiv"
        elif "America/New_York" in self.zones[self.country]:
            self.zone = "America/New_York"
        self.keyboard = "ua" if self.uk and "ua" in self.layouts else "us"
        self.autologin = False
        self.identity = {"name": "", "login": "", "host": "driftlark"}
        self.fields = {}
        self.clock = QTimer(self)
        self.clock.setInterval(15000)
        self.clock.timeout.connect(self.local_time)

    def dropdown(self, title, choices, value, change):
        self.text(title, 14, True)
        from PyQt6.QtWidgets import QListView, QStyledItemDelegate
        box = ui.Dropdown()
        box.setView(QListView())
        box.setItemDelegate(QStyledItemDelegate(box))
        box.setAccessibleName(title)
        box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        box.setMinimumContentsLength(10)
        box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        box.setMaxVisibleItems(10)
        surface, edge = ("#ecf5ff","#7793af") if ui.light else ("#12223d","#486387")
        box.setStyleSheet(f"""
            QComboBox {{padding:9px 14px;border-radius:12px;border:1px solid {edge};background:{surface}}}
            QComboBox::drop-down {{border:none;width:30px}}
            QComboBox:focus {{border-color:{ui.accent}}}
            QComboBox QAbstractItemView {{background:{surface};selection-background-color:#20699d;
                selection-color:white;outline:0;padding:5px}}
            QComboBox QAbstractItemView::item {{min-height:28px}}
        """)
        for code, text in choices.items():
            box.addItem(text, code)
        box.setCurrentIndex(box.findData(value))
        box.currentIndexChanged.connect(lambda i: change(box.itemData(i)) if i >= 0 else None)
        self.content.addWidget(box)
        return box

    def choose_language(self, value):
        self.locale = value
        if self.uk != value.startswith("uk"):
            self.uk = value.startswith("uk")
            QTimer.singleShot(0,self.render)

    def region_page(self):
        t = self.t
        self.locale_box = self.dropdown(t("Мова системи", "System language"), prefs.LOCALES,
                                        self.locale, self.choose_language)
        countries = {}
        for code in self.zones:
            name = QLocale.territoryToString(QLocale.codeToTerritory(code)) if code != "UTC" else "UTC"
            countries[code] = f"{name}  ·  {code}"
        if self.uk:
            countries.update({k: v for k,v in {"UA":"Україна  ·  UA","US":"США  ·  US",
                "GB":"Велика Британія  ·  GB","DE":"Німеччина  ·  DE","PL":"Польща  ·  PL",
                "FR":"Франція  ·  FR"}.items() if k in countries})
        countries = dict(sorted(countries.items(), key=lambda item: item[1]))
        self.country_box = self.dropdown(t("Країна або регіон", "Country or region"), countries,
                                         self.country, self.change_country)
        self.zone_box = self.dropdown(t("Часовий пояс", "Time zone"),
            {z:z.replace("_"," ") for z in self.zones[self.country]}, self.zone, self.change_zone)
        self.local = self.row(t("Місцевий час", "Local time"), "")
        self.local_time()
        self.clock.start()

    def change_country(self, code):
        self.country = code
        self.zone_box.clear()
        for zone in self.zones[code]:
            self.zone_box.addItem(zone.replace("_"," "), zone)
        default = {"UA":"Europe/Kyiv","US":"America/New_York"}.get(code)
        if default in self.zones[code]:
            self.zone_box.setCurrentIndex(self.zone_box.findData(default))

    def change_zone(self, zone):
        self.zone = zone
        self.local_time()

    def local_time(self):
        tz = QTimeZone(self.zone.encode())
        when = QDateTime.currentDateTimeUtc().toTimeZone(tz)
        self.local.setText(when.toString("dd.MM.yyyy   HH:mm") if tz.isValid() else "—")

    def keyboard_page(self):
        t = self.t
        self.keyboard_box = self.dropdown(t("Основна розкладка", "Primary layout"),
            dict(sorted(self.layouts.items(), key=lambda item: item[1].casefold())),
            self.keyboard, self.change_keyboard)
        self.keys = ui.box(g=6)
        self.content.addLayout(self.keys)
        self.typing = QLineEdit()
        self.typing.setPlaceholderText(t("Натисніть літери на екрані", "Click letters on the screen"))
        self.typing.setAccessibleName(t("Пробне введення", "Sample text"))
        self.typing.setMaxLength(128)
        self.typing.setClearButtonEnabled(True)
        self.content.addWidget(self.typing)
        self.hint = self.text("", 14)
        self.change_keyboard(self.keyboard)
        self.text(t("Фізична клавіатура зберігає розкладку Live-сеансу.",
                    "The physical keyboard keeps the Live session layout."), 14)

    def change_keyboard(self, code):
        self.keyboard = code
        self.typing.clear()
        ui.clear(self.keys)
        letters = prefs.KEYS.get(code)
        self.typing.setVisible(bool(letters))
        if letters:
            for keys in letters[1:]:
                line = ui.box(h=True, g=3)
                self.keys.addLayout(line)
                line.addStretch()
                for char in keys:
                    key = ui.btn(char, lambda ch=char: self.typing.insert(ch))
                    key.setProperty("chip", True)
                    key.setFixedSize(28, 34)
                    key.setStyleSheet("padding:0;border-radius:8px")
                    line.addWidget(key)
                line.addStretch()
        else:
            self.keys.addWidget(ui.label(self.t("Немає зразка клавіш.", "Key preview unavailable.")))
        self.hint.setText(self.t("Для входу також буде доступна англійська (US).",
                                 "English (US) will also be available for sign-in.") if code != "us" else "")
        self.next.setEnabled(code in self.layouts and "us" in self.layouts)

    def account_page(self):
        t = self.t
        self.text(t("Пароль потрібен для sudo й розблокування. Його можна створити автоматично.",
                    "Use a password for sudo and unlocking. You can generate one below."), 14)
        for key, caption in [("name",t("Повне ім’я","Full name")), ("login",t("Логін","Username")),
                             ("host",t("Назва комп’ютера","Computer name")), ("password",t("Пароль","Password")),
                             ("repeat",t("Повторіть пароль","Confirm password"))]:
            line = ui.box(h=True, g=8)
            self.content.addLayout(line)
            title = ui.label(caption)
            title.setWordWrap(True)
            line.addWidget(title, 2)
            field = QLineEdit()
            field.setAccessibleName(caption)
            title.setBuddy(field)
            if key in self.identity:
                field.setText(self.identity[key])
                field.textChanged.connect(lambda text, k=key: self.identity.update({k:text}))
            else:
                field.setEchoMode(QLineEdit.EchoMode.Password)
                field.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            field.textChanged.connect(self.validate_account)
            line.addWidget(field, 3)
            self.fields[key] = field
        automatic = ui.QCheckBox(t("Входити автоматично після запуску","Sign in automatically at startup"))
        line = ui.box(h=True)
        caption = ui.label(automatic.text(), 14)
        caption.setWordWrap(True)
        automatic.setAccessibleName(automatic.text())
        automatic.setText("")
        caption.setBuddy(automatic)
        line.addWidget(caption, 1)
        line.addWidget(automatic)
        automatic.setChecked(self.autologin)
        automatic.toggled.connect(lambda state: setattr(self,"autologin",state))
        self.content.addLayout(line)
        self.text(t("За автовходу кожен, хто запустить комп’ютер, отримає доступ до ваших файлів.",
                    "With automatic sign-in, anyone who starts this computer can access your files."),13)
        self.content.addWidget(ui.btn(t("Згенерувати пароль","Generate password"),self.generate_password))
        self.feedback = self.text("", 14, True)
        self.validate_account()
        self.fields["name"].setFocus()

    def generate_password(self):
        import secrets
        t=self.t
        secret=secrets.token_urlsafe(15)
        dialog=ui.QMessageBox(self)
        dialog.setWindowTitle(t("Пароль адміністратора","Administrator password"))
        dialog.setText(t("Збережіть цей пароль для sudo й розблокування.","Save this password for sudo and unlocking."))
        dialog.setInformativeText(secret)
        dialog.setStandardButtons(ui.QMessageBox.StandardButton.Ok|ui.QMessageBox.StandardButton.Cancel)
        dialog.setDefaultButton(ui.QMessageBox.StandardButton.Cancel)
        if dialog.exec()==ui.QMessageBox.StandardButton.Ok:
            for key in ("password","repeat"):
                self.fields[key].setText(secret)
        dialog.setInformativeText("")
        dialog.deleteLater()

    def validate_account(self):
        t = self.t
        messages = {
            "name": t("Введіть ім’я без ком і двокрапок.", "Enter your name without commas or colons."),
            "login": t("Почніть з малої латинської літери. Можна додати цифри, дефіс і підкреслення. До 32 знаків.",
                       "Start with a lowercase Latin letter. Use lowercase letters, digits, hyphens or underscores. Max 32 characters."),
            "reserved": t("Цей логін зайнятий. Виберіть інший.", "This username is taken. Choose another."),
            "host": t("Використовуйте малі латинські літери, цифри й дефіси між ними. До 63 знаків.",
                      "Use lowercase letters, digits and internal hyphens. Max 63 characters."),
            "password": t("Введіть або згенеруйте пароль.", "Enter or generate a password."),
            "repeat": t("Паролі не збігаються.", "Passwords do not match."),
        }
        error = prefs.account_error(*(self.fields[key].text() for key in
            ("name","login","host","password","repeat")), self.reserved)
        self.feedback.setText(messages.get(error, t("Дані перевірено.", "Account details checked.")))
        self.next.setEnabled(error is None)
        return error is None

    def clear_form(self):
        self.clock.stop()
        for field in self.fields.values():
            field.textChanged.disconnect()
            if field.echoMode() == QLineEdit.EchoMode.Password:
                field.clear()
        self.fields.clear()

    def settings_plan(self):
        return {"locale": self.locale, "territory": self.country, "timeZone": self.zone,
                "keyboard": [self.keyboard] if self.keyboard == "us" else [self.keyboard, "us"],
                "account": {"fullName": self.identity["name"].strip(), "username": self.identity["login"],
                            "hostname": self.identity["host"], "sudo": True, "autologin": self.autologin}}
