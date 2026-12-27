<p align="center">
  <img src="docs/assets/driftlark.png" width="144" alt="DriftLark">
</p>
<h1 align="center">DriftLark Linux</h1>
<p align="center">Дистрибутив для розробки на ПК й ноутбуках</p>
<p align="center">
  <a href="https://github.com/LarkLinux/DriftLark/actions/workflows/checks.yml"><img src="https://github.com/LarkLinux/DriftLark/actions/workflows/checks.yml/badge.svg" alt="Checks"></a>
  <img src="https://img.shields.io/badge/nightly-9-445CFF" alt="nightly9">
  <img src="https://img.shields.io/badge/amd64-UEFI-00BFD7" alt="amd64 UEFI">
</p>
<p align="center">
  <a href="README.md">English</a> ·
  <a href="docs/workstation.md">Розробка та ШІ-агенти</a> ·
  <a href="docs/virtualbox.md">Збірка</a> ·
  <a href="qa/matrix.md">Тестування</a> ·
  <a href="https://github.com/LarkLinux/DriftLark/issues">Повідомити про помилку</a>
</p>

DriftLark побудовано на Debian 13 з KDE Plasma та Wayland. У терміналі команда `lark dev` визначає стек проєкту, перевіряє інструменти й підбирає кількість паралельних задач з урахуванням вільної пам’яті та живлення ноутбука.

> **Стан nightly9** — вихідний код у розробці. ISO, готові DEB і ключі підпису до репозиторію не входять. Завантаження й установку цієї версії ще потрібно перевірити на окремій машині.

## Один коміт, два варіанти правки

Припустімо, ви хочете порівняти дві правки від локального ШІ-агента. У встановленій DriftLark відкрийте Git-проєкт і створіть дві сесії з одного коміту.

```bash
lark dev doctor
lark agent start first
lark agent start second
```

Якщо у вашому коміті є сценарій `agent.py` з параметром `--strategy`, запустіть його в обох сесіях. Підставте власні команди, якщо використовуєте інший інструмент.

```bash
lark agent run first -- python3 agent.py --strategy small
lark agent run second -- python3 agent.py --strategy fast
lark agent compare first second
lark agent diff first
```

Сесії працюють із копіями Git HEAD без мережі. Незакомічені зміни залишаються у вашому каталозі. Перевірте коміт на наявність секретів перед запуском. Моделі й SDK встановлюєте самостійно. [Як працюють обмеження та перенесення змін](docs/workstation.md)

## Перевірка вихідного коду

На Linux з Git, Bash і Python 3.12+ можна перевірити системну логіку без запуску ВМ, компіляції ядра й створення ISO.

```bash
git clone https://github.com/LarkLinux/DriftLark.git
cd DriftLark
python3 -B qa/offline.py
bash qa/identity.sh
python3 -B build/vbox_kit.py pack
```

Остання команда готує архів вихідних файлів і контрольні суми в `out/virtualbox/`. Для повної збірки підготуйте [Debian 13 amd64 у VirtualBox](docs/virtualbox.md). Якщо збираєте образ безпосередньо на Debian, дивіться [інструкцію для Live ISO](docs/live-build.md).

## Як влаштована система

| Компонент | Що можна зробити |
| --- | --- |
| [LarkBuild](build/larkbuild.py) | Порівняти вхідні файли з попередньою збіркою й повторно використати кеш. |
| [LarkBoot і LarkRamfs](docs/larkboot.md) | Перевірити initramfs та випробувати нове ядро, зберігши резервне. |
| [LarkPkg і LarkUpdate](docs/larkpkg.md) | Переглянути план змін пакетів і працювати з підписаними каналами APT. |
| [LarkRepo](docs/local-repo.md) | Підготувати локальний канал testing у збирачі. |
| [LarkDoctor і LarkRecovery](docs/system.md) | Зібрати діагностику й перевірити стан системи перед відновленням. |
| [Calamares](installer/) | Простежити шлях від вибору диска до налаштування встановленої системи. |

## Участь у розробці

У звіті про помилку вкажіть коміт, обладнання або параметри ВМ, кроки відтворення й фактичний результат. Перед публікацією журналів приберіть токени, особисті дані та ключі.

Для змін системних компонентів додайте тест у [qa/](qa/). Для змін завантажувача чи встановлювача вкажіть, які [сценарії у ВМ](qa/README.md) перевірили. Інтерфейси між оболонкою та системою описано в [контракті GUI](docs/gui-contract.md).
