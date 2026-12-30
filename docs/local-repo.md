# Локальний канал testing для VirtualBox

Спочатку зберіть системні DEB. Готові пакети до репозиторію не входять.

## Передавання

Після [налаштування Debian 13 amd64](virtualbox.md) звірте відбиток ключа SSH з консоллю ВМ. У PowerShell з кореня проєкту виконайте

```powershell
$python = 'python'
& $python -B build\vbox_transfer.py send
& $python -B build\vbox_transfer.py seed
ssh -t -i "$HOME/.ssh/driftlark_build" -p 42223 larkbuild@127.0.0.1
```

Команда send передає вихідні файли, seed бере DEB з out/larkcore-build/system-debs. Обидві перевіряють SHA-256 у гостьовій системі.

## Перевірка в Debian

Для перевірки залежностей потрібні актуальні індекси Debian main і non-free-firmware. Якщо збирач ще не підготовлено, встановіть інструменти

```bash
sudo apt-get update
sudo apt-get install python3 apt-utils dpkg gnupg gpgv openssl pinentry-curses
```

Далі працюйте від імені larkbuild без sudo. Під час init задайте пароль тестового ключа.

```bash
cd ~/larkbuild/current
export GPG_TTY="$(tty)"
python3 -B release/local_repo.py init
python3 -B release/local_repo.py publish
python3 -B release/local_repo.py check
```

У DriftLark пакет driftlark-fastfetch містить Fastfetch із вбудованим логотипом. У Debian-збирачі перевіряйте встановлений пакет командою fastfetch --logo DriftLark. Для скриптів використовуйте fastfetch --format json.

init створює окремий ключ GPG та сертифікат TLS на рік у ~/larkbuild/repo-test. Залиште signing/ і localhost.key у ВМ. Для публічних випусків потрібні окремі ключі.

publish перевіряє суми, формує підписаний знімок у public/snapshots, перевіряє залежності й перемикає public/channels/testing. Повторіть публікацію до завершення 14-денного строку дії індексу.

check тимчасово відкриває https://127.0.0.1:8443/channels/testing лише в гості. APT використовує окремі списки, [Signed-By](https://manpages.debian.org/trixie/apt/apt-secure.8.en.html) та [CAInfo](https://manpages.debian.org/trixie/apt/apt-transport-https.1.en.html). Перевірка завантажує driftlark-utils, звіряє SHA-256 і зупиняє сервер. Пакет не встановлюється, системні джерела APT не змінюються.

Для ручного перегляду запустіть `python3 -B release/local_repo.py serve`. Зупинка через Ctrl+C. Після зміни знімка перезапустіть сервер.

## Після наступного пакування

Коли з’явиться експорт ~/larkbuild/out/latest-packages з новою версією driftlark-utils, виконайте

```bash
python3 -B release/local_repo.py publish --from-build packages
python3 -B release/local_repo.py check
```

Якщо вміст DEB змінився, підвищте версію перед пакуванням. Канал відхиляє заміну пакета з тим самим номером версії.
