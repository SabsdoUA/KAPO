# KAPO marketplace

Маркетплейс із React-фронтендом і Django-бекендом. Основна локальна версія працює на **http://localhost:8080**.

## Швидкий запуск у Windows

Потрібні Node.js 24 LTS (npm), Python 3.13 та uv.

```powershell
powershell.exe -NoProfile -File .\scripts\dev\alpha.ps1
```

Команда встановлює відсутні залежності, збирає фронтенд, застосовує міграції та запускає застосунок. Зупинка: Ctrl+C. Локальна база й фотографії зберігаються в `artifacts/alpha/catalog.sqlite3`; повторний запуск їх зберігає.

Перевірка працюючого застосунку:

```powershell
powershell.exe -NoProfile -File .\scripts\dev\alpha.ps1 -Check
```

## Структура

| Папка | Призначення |
| --- | --- |
| `frontend/` | React, маршрути, компоненти, стилі й публічні ресурси |
| `backend/` | Gateway та окремі Django-сервіси; Marketplace володіє каталогом і даними оголошень |
| `packages/` | API/event-контракти та спільні інфраструктурні утиліти |
| `spec-kit/` | Специфікації, плани, завдання, шаблони, команди та документація |
| `infrastructure/` | Docker, Compose та конфігурації середовищ |
| `scripts/` | Запуск, налаштування й перевірки |
| `tests/` | Unit, contract та integration-перевірки |
| `.github/` | GitHub Actions CI |
| `artifacts/` | Локальні бази, кеші, журнали, резервні копії; виключено з Git |

Кореневі `pyproject.toml` і `uv.lock` керують Python workspace. Кожен сервіс у `backend/` має власний пакет і володіє своїми даними. `.venv/` та `frontend/node_modules/` — локальні залежності, виключені з Git.

## Розробка й перевірки

```powershell
npm --prefix frontend run build
npm --prefix frontend run lint
npm --prefix frontend run api:check
pwsh -File scripts/test/check.ps1 -Suite unit
pwsh -File scripts/test/check.ps1 -Suite contract
```

Для роботи над інтерфейсом залиште Alpha на 8080 і запустіть `npm --prefix frontend run dev` в іншому терміналі. Vite використовує окремий dev-порт і проксіює API на 8080. `KAPO_DEV_API_ORIGIN` дозволяє явно задати інший бекенд.

Для повного Docker-профілю: `pwsh -File scripts/dev/bootstrap.ps1 -Profile full -Providers fake`. Він також використовує 8080, тому попередньо зупиніть Alpha.

## Spec Kit

Усі його матеріали зібрані в [spec-kit/](spec-kit/README.md). Поточна специфікація: [KAPO marketplace](spec-kit/specs/001-kapo-marketplace/spec.md). Архітектурні рішення й історія перевірок: [документація](spec-kit/docs/).

## Можливості поточної Alpha

Каталог, категорії, пошук, сортування, деталі, локально збережені обрані оголошення, SK/EN, теми та публікація з фотографіями. Зображення очищуються й зберігаються з оголошенням. Авторизація, чат, платежі та інші майбутні інтеграції описані у Spec Kit; екрани входу зараз демонстраційні.

## Завантаження на GitHub

Додайте вихідні файли до репозиторію. `.gitignore` виключає `.env`, бази, фото користувачів у базі, резервні копії, кеші, залежності та результати збірки. `.env.example` — приклад налаштувань без локальних секретів. Не завантажуйте всю локальну папку через вебінтерфейс без урахування `.gitignore`; використовуйте Git або підготовлений архів вихідних файлів.

```powershell
git init
git add .
git status
# Перевірте список файлів, потім створіть коміт і додайте ваш remote.
```

Повторно створити архів вихідних файлів: `python scripts/release/package-source.py`. Результат: `artifacts/github/kapo-source.zip`.
