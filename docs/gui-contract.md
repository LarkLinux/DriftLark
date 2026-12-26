# Интерфейс оболочки

## Проекты

Пакет `driftlark-projects` поставляет исполняемый файл и использует класс `Driftlark::Projects` из [apps/projects/projects.h](../apps/projects/projects.h). Qt-приложение может собрать исходники библиотеки вместе с оболочкой или вызывать исполняемый файл через QProcess, передавая аргументы отдельно. Обрабатывайте результат вне потока GUI. Виджет Plasma открывает оконное приложение, которое разрабатывает команда GUI. Текущий `driftlark-projects` принимает команды и пишет JSON в stdout.

| Вызов | Данные | Результат |
| --- | --- | --- |
| `driftlark-projects list [строка]` | Поиск по имени без учёта регистра | `projects`, `revision`, `schemaVersion` |
| `driftlark-projects put REV` | Объект проекта через stdin | Сгенерированный или существующий `id` и обновлённый профиль |
| `driftlark-projects remove REV UUID` | Ревизия прочитанного профиля, UUID | Обновлённый профиль |
| `driftlark-projects launch UUID [dolphin kate konsole] [--allow-partial]` | Без списка открываются выбранные в записи приложения | Код операции и `actions` с результатом по каждому приложению |
| `driftlark-projects recover` | Вызывается после согласия восстановить предыдущую копию | Новая ревизия и путь сохранённого повреждённого оригинала |

Пример тела для создания:

```json
{
  "name": "Магазин",
  "rootPath": "/home/alex/Проекты/Мой магазин",
  "document": "README.md",
  "apps": ["dolphin", "kate", "konsole"],
  "pinned": true
}
```

Для изменения передайте существующий `id` и все поля. `document` можно оставить пустым. Значение `pinned` использует GUI для порядка отображения. При `revision_conflict` перечитайте профиль перед повтором. Сохраняйте выбранный UUID отдельно от позиции строки.

При `partial_confirmation_required` приложения ещё не запущены. Покажите проблемы по списку `actions` и разрешите открыть только элементы со статусом `ready`. В следующем вызове передайте их идентификаторы. После `launch_incomplete` разрешите повторить только действия со статусом, отличным от `started`. `started` означает, что адаптер запустил процесс. Блокируйте повторный запуск из GUI до получения ответа.

Профиль лежит в `$XDG_CONFIG_HOME/driftlark/projects.json` или `~/.config/driftlark/projects.json`. Для неизвестной версии `list` возвращает `readOnly`, код `schema_unsupported` и исходный объект в `profile`. При `profile_corrupt` предложите явное восстановление из `projects.json.bak`. `recover` сохраняет оригинал в отдельном файле. Удаление записи меняет только JSON.

Коды для локализации на en, uk и ru:

- Профиль и ввод: `invalid_json`, `invalid_project`, `invalid_application`, `schema_unsupported`, `profile_corrupt`, `storage_unavailable`, `profile_busy`, `revision_conflict`, `revision_exhausted`.
- Приложения и ресурсы: `project_missing`, `folder_unavailable`, `document_unavailable`, `application_unavailable`, `partial_confirmation_required`, `launch_busy`, `launch_incomplete`, `start_failed`, `ready`, `started`.
- Восстановление: `backup_unavailable`, `recovery_not_needed`.

## Первый запуск

Вызывайте `driftlark-welcome status` при входе, чтобы прочитать `flowVersion`, `disposition`, `offerOnLogin` и ключи шагов в `steps`. После завершения вызовите `complete`, при пропуске используйте `skip`. Окно можно открыть повторно из меню. Настройки сохраняются средствами Plasma, учёт прохождения мастера — отдельно в `welcome.json`.

| Шаг | Системная интеграция |
| --- | --- |
| `language` | Язык и раскладка пользователя через штатные параметры Plasma. В образ входят локали en_US, uk_UA и ru_RU. |
| `appearance` | Темы разработчика оболочки и штатный диалог масштаба KDE с подтверждением. |
| `updates` | `driftlark-updates status` выдаёт состояние сети, места, питания и dpkg. Для просмотра и установки программ используется Discover. |

## Диагностика

Показывайте JSON `driftlark-diagnostics` перед сохранением в выбранный пользователем файл. Отчёт содержит только предусмотренные поля. При значении `null` счётчик прошивок недоступен в текущем сеансе. Серийный суффикс и токен подтверждения диска из `driftlark-installer-disks` относятся к установщику и в отчёт не включаются.
