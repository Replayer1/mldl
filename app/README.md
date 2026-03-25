# mldl - CLI-загрузчик манги (MangaLib + Usagi)

`mldl` - консольное приложение для скачивания глав манги по прямой ссылке на тайтл.

Инструмент:
- получает список глав,
- скачивает страницы,
- собирает результат в `folder`, `cbz`, `pdf` или `cbz-all-in-one`.

Поддерживаемые источники:
- `mangalib.me`
- `mangalib.org`
- `mangalist.org`
- `slashlib.me`, `slashlib.org`
- `ranobelib.me`, `ranobelib.org`
- `hentailib.me`, `hentailib.org`
- `web.usagi.one`

> Используйте приложение только для контента, который вы имеете право скачивать.

---

## 1) Описание

`mldl` работает как CLI с двумя основными командами:

- `list` - получить список глав (с `item_number` для выбора)
- `download` - скачать выбранные главы в нужных форматах

Ключевые возможности:
- выбор глав: `--chapter`, `--range`, `--all`
- экспорт в один или несколько форматов за запуск (`--format cbz pdf`)
- выбор ветки перевода (`--branch first|last`)
- управление скоростью/устойчивостью (`--delay-ms`, `--max-retries`, `--timeout-ms`, `--parallel-pages`)
- авторизация через `.env` или флаг `--auth-token`
- автоматическое формирование метаданных (`Titel.txt`, `List.txt`)

Как устроен вывод:
- промежуточные данные хранятся в `cache/`
- успешно созданные `cbz` (когда нет ошибок) переносятся в `downloads/`
- для смешанных форматов (`pdf`, `folder`) файлы остаются в `cache/`

---

## 2) Зависимости

### 2.1 Python-зависимости (общие для Linux/Windows)

Минимально:
- Python `3.10+`
- pip

Пакеты приложения (устанавливаются автоматически):
- `requests>=2.31`
- `Pillow>=10.0`
- `cloudscraper>=1.2.71`

Dev-зависимости (по желанию, для тестов):
- `pytest>=8.0`

### 2.2 Зависимости для Linux

Обязательно:
- Python `3.10+`
- `python3-venv` (для виртуального окружения)

Полезные системные утилиты:
- `git` (если вы получаете проект из репозитория)
- `bash` (для запуска корневого лаунчера `./mldl`)

### 2.3 Зависимости для Windows

Обязательно:
- Python `3.10+` (с включенной опцией `Add python.exe to PATH`)
- PowerShell или CMD

Полезно:
- `git` (если клонируете репозиторий)

Примечание по запуску:
- В корне есть скрипт `./mldl` для Unix-среды.
- На Windows используйте установленную команду `mldl` (после `pip install -e app`) или запуск через `python -m mldl`.

---

## 3) Установка (Linux, step by step)

Ниже командами предполагается, что вы находитесь в корне проекта.

### Шаг 1. Проверить Python

```bash
python3 --version
```

Ожидается версия `3.10` и выше.

### Шаг 2. Создать и активировать venv

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Шаг 3. Обновить pip

```bash
python -m pip install --upgrade pip
```

### Шаг 4. Установить приложение

```bash
pip install -e app
```

### Шаг 5. Настроить `.env`

Создайте файл `.env` в корне проекта и добавьте нужные значения (можно копировать из `app/.env.example`).

Минимальный пример:

```env
MANGALIB_COOKIES=
MANGALIB_AUTHORIZATION=
API_BASE=https://api.cdnlibs.org/api
IMAGE_HOST=
REQUEST_DELAY_MS=350
MAX_RETRIES=4
TIMEOUT_MS=25000
USE_CLOUDSCRAPER=1
USER_AGENT=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36
```

### Шаг 6. Проверить запуск

```bash
mldl --help
```

Дополнительно (если хотите запуск через корневой лаунчер):

```bash
chmod +x ./mldl
./mldl --help
```

---

## 4) Установка (Windows, step by step)

Ниже команды для PowerShell, из корня проекта.

### Шаг 1. Проверить Python

```powershell
py --version
```

Ожидается `3.10` и выше.

### Шаг 2. Создать и активировать venv

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Если политика выполнения блокирует активацию:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### Шаг 3. Обновить pip

```powershell
python -m pip install --upgrade pip
```

### Шаг 4. Установить приложение

```powershell
pip install -e .\app
```

### Шаг 5. Создать `.env`

Создайте `.env` в корне проекта и заполните по шаблону `app/.env.example`.

### Шаг 6. Проверить запуск

```powershell
mldl --help
```

Альтернативный запуск без установки entry-point:

```powershell
$env:PYTHONPATH = "app/src"
python -m mldl --help
```

---

## 5) Инструкция к использованию

### 5.1 Базовый синтаксис

```bash
mldl <команда> [параметры]
```

Доступные команды:
- `mldl list <URL>`
- `mldl download <URL> ...`

Поддерживаемые URL:
- MangaLib-совместимые: `https://<host>/.../manga/{id--slug}`
- Usagi: `https://web.usagi.one/{slug}`

### 5.2 Главные команды

### `mldl list`

Назначение:
- выводит список глав с `item_number` для дальнейшего скачивания.

Основной вызов:

```bash
mldl list "<URL>"
```

Дополнительно:
- `--json` - JSON-вывод вместо табличного текста

### `mldl download`

Назначение:
- скачивает выбранные главы и экспортирует в указанные форматы.

Обязателен один режим выбора (ровно один):
- `--chapter N`
- `--range A-B`
- `--all`

Основной вызов:

```bash
mldl download "<URL>" --chapter 1 --format cbz
```

### 5.3 Вспомогательные флаги

Общие сетевые флаги (для `list` и `download`):
- `--delay-ms <int>` - минимальная задержка между HTTP-запросами
- `--max-retries <int>` - число повторов при временных ошибках
- `--timeout-ms <int>` - таймаут одного запроса
- `--auth-token <token>` - токен Bearer, приоритет выше `.env`

Флаги `download`:
- `--format <...>` - `folder`, `cbz`, `pdf`, `cbz-all-in-one` (можно несколько)
- `--branch first|last` - выбрать первую/последнюю ветку перевода
- `--parallel-pages <int>` - сколько страниц главы качать параллельно
- `--keep-pages` - не удалять исходные картинки после конвертации
- `--image-host <host>` - вручную задать хост изображений

Примеры корректных комбинаций:
- `--format cbz`
- `--format cbz pdf`
- `--all --format cbz-all-in-one`

### 5.4 Что выводит CLI

`list` (обычный режим):
- заголовок с названием манги
- число глав
- таблица `item_number | том | глава | название | веток`

`download`:
- стадия 1/2: скачивание (прогресс по главам + страницам)
- стадия 2/2: преобразование
- итоговый отчет (`запрошено`, `успешно`, `ошибки`, `созданные файлы`)

---

## 6) Примеры сценариев (с кратким ожидаемым результатом)

Ниже в командах используйте реальный URL тайтла вместо `<URL>`.

### Сценарий 1. Получить список глав

```bash
mldl list "<URL>"
```

Что будет на выходе:
- текстовый список глав с `item_number`, который нужен для `--chapter`/`--range`.

### Сценарий 2. Получить список в JSON

```bash
mldl list "<URL>" --json
```

Что будет на выходе:
- JSON-объект с секциями `manga` и `chapters`.

### Сценарий 3. Скачать одну главу в CBZ

```bash
mldl download "<URL>" --chapter 1 --format cbz
```

Что будет на выходе:
- прогресс скачивания и конвертации;
- итоговый отчет;
- созданный `.cbz` (при полностью успешной операции - в `downloads/<manga>/`).

### Сценарий 4. Скачать одну главу в PDF

```bash
mldl download "<URL>" --chapter 1 --format pdf
```

Что будет на выходе:
- файл `.pdf` в `cache/<manga>/pdf/` + итоговый отчет.

### Сценарий 5. Скачать диапазон глав как папки с изображениями

```bash
mldl download "<URL>" --range 10-15 --format folder
```

Что будет на выходе:
- для каждой главы папка с изображениями в `cache/<manga>/pages/...`.

### Сценарий 6. Скачать все главы сразу в два формата

```bash
mldl download "<URL>" --all --format cbz pdf
```

Что будет на выходе:
- набор `.cbz` и `.pdf`;
- для `cbz` при полном успехе файлы будут перенесены в `downloads/`.

### Сценарий 7. Собрать все выбранные главы в один общий CBZ

```bash
mldl download "<URL>" --all --format cbz-all-in-one
```

Что будет на выходе:
- один архив `<название_тайтла>.cbz`, внутри главы разложены по подпапкам.

### Сценарий 8. Осторожный режим (меньше риск блокировки)

```bash
mldl download "<URL>" --all --format cbz --parallel-pages 1 --delay-ms 900 --max-retries 5
```

Что будет на выходе:
- более медленное, но обычно более стабильное скачивание на защищенных источниках.

### Сценарий 9. Передать токен прямо в команду

```bash
mldl download "<URL>" --chapter 1 --format cbz --auth-token "Bearer <TOKEN>"
```

Что будет на выходе:
- запуск с приоритетом токена из флага над значением из `.env`.

### Сценарий 10. Пример для Usagi

```bash
mldl download "https://web.usagi.one/two_people_s_time" --range 1-3 --format pdf
```

Что будет на выходе:
- скачивание глав 1-3 с HTML-источника Usagi и экспорт в PDF.

---

## 7) Коды выхода

- `0` - успешно
- `2` - ошибка URL
- `3` - ошибка выбора глав
- `4` - блокировка запросов (403/1020)
- `5` - ошибка API
- `6` - прочая ошибка приложения
- `7` - часть глав не скачана/не сконвертирована
- `130` - прервано пользователем (`Ctrl+C`)

---

## 8) Типичные проблемы

### `Блокировка запросов: 403/1020`

Что делать:
- обновить `MANGALIB_COOKIES`/`MANGALIB_AUTHORIZATION`
- увеличить `--delay-ms`
- снизить `--parallel-pages` до `1-2`
- использовать другой IP/VPN

### `Ошибка URL`

Что проверить:
- поддерживается ли домен
- соответствует ли путь формату `/manga/{id--slug}` или `/{slug}` для Usagi

### Пустой список глав

Чаще всего причина - авторизация.
Добавьте актуальные cookies или Bearer-токен в `.env`.

---

## 9) Мини-проверка после установки

```bash
mldl --help
mldl list "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663"
mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" --chapter 1 --format cbz
```
