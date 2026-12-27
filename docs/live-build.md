# DriftLark Live ISO

## Сборка на Debian 13 amd64

На сборочном узле подключите deb-src для trixie с ключом Debian. Сборка Calamares использует точную версию исходного пакета из трёх строк команды ниже. Узлу нужны 35–40 ГиБ свободного пространства и доступ к зеркалам Debian и Debian Snapshot.

```bash
sudo apt-get update
sudo apt-get install git build-essential cmake qt6-base-dev dpkg-dev python3 \
  live-build debootstrap xorriso squashfs-tools zstd dosfstools mtools cpio \
  debian-archive-keyring ca-certificates apt-utils grub-common initramfs-tools-core
sudo apt-get build-dep calamares=3.3.14-1
bash ci/check.sh
sudo bash build/build-iso.sh
```

Скрипт сохраняет ISO, список пакетов, DEB, журналы и SHA-256 в новом каталоге `out/build.*`. Снимок содержимого образа задаёт [build/snapshot.txt](../build/snapshot.txt). Для установщика применяется патч к исходникам Calamares 3.3.14-1. Изменение этой версии требует повторной проверки патча и сценариев выбора диска.

Первая успешная установка пакетов сохраняет сжатую файловую систему Live в `out/.live-cache`. Следующие сборки в том же каталоге вывода восстанавливают установленные пакеты, обновляют изменившиеся локальные DEB и заново выполняют сборку initramfs, GRUB и ISO. Смена снимка Debian, списка пакетов или их зависимостей создаёт отдельную запись. Для сборки без кеша файловой системы задайте `DRIFTLARK_LIVE_CACHE=0`.

Если есть завершённая сборка, укажите её каталог, чтобы взять готовый Calamares при совпадении патча. Если кеш файловой системы ещё пуст, скрипт может заполнить его из совместимого ISO после проверки SHA-256. Для несовместимого ISO сборка использует кеш скачанных пакетов, если сохранился тот же снимок Debian.

```bash
sudo env DRIFTLARK_PREVIOUS_BUILD=/path/to/out/build.previous bash build/build-iso.sh
```

Перед выпуском `SHA256SUMS` сборка проверяет каталог UEFI и все три записи GRUB. Скрипт сопоставляет файлы внутри ISO, версию из заголовка ядра и модули внутри initramfs. Для отдельной проверки используйте `bash build/verify-iso.sh path/to/driftlark-amd64.hybrid.iso`.
