# mldl - CLI загрузчик манги (MangaLib)

`mldl` - консольное приложение для скачивания глав манги по прямой ссылке на тайтл.

Поддерживаются режимы скачивания:
- одна глава,
- диапазон глав,
- все главы.

Поддерживаемые форматы:
- `folder` (папки с изображениями),
- `cbz`,
- `pdf`,
- `cbz-all-in-one` (вся выбранная манга в одном `.cbz`).

> Важно: используйте инструмент только для контента, который вы имеете право скачивать.

## Как это работает

1. Из ссылки вида `https://mangalib.me/ru/manga/18743--slug?...` извлекается `slug_url`.
2. Приложение обращается к API `https://api.cdnlibs.org/api`:
   - `/manga/{slug}` - метаданные,
   - `/manga/{slug}/chapters` - список глав,
   - `/manga/{slug}/chapter?volume=...&number=...&branch_id=...` - страницы главы,
   - `/constants?fields[]=imageServers` - сервер изображений для скачивания.
3. Изображения загружаются с ограничением частоты запросов и ретраями.
4. Результат сохраняется в выбранном формате.

## Возможности

- Разбор прямой ссылки на мангу.
- Выбор глав:
  - `--chapter N`
  - `--range A-B`
  - `--all`
- Экспорт в `folder`, `cbz`, `pdf`, `cbz-all-in-one`.
- Одновременный экспорт в несколько форматов (`--format cbz pdf`).
- Ограничение скорости (`--delay-ms`) и повторные попытки (`--max-retries`).
- Выбор ветки перевода (`--branch first|last`).
- Параллельная загрузка страниц (`--parallel-pages`).

## Установка

## Требования

- Python 3.10+

### Вариант 1: запуск из исходников

```bash
pip install -e .
```

После установки команда доступна как `mldl`.

### Вариант 2: без установки скрипта

```bash
PYTHONPATH=src python -m mldl --help
```

## Конфигурация через .env

Можно создать файл `.env` в корне проекта (пример есть в `.env.example`):

```env
MANGALIB_COOKIES=
API_BASE=https://api.cdnlibs.org/api
IMAGE_HOST=
REQUEST_DELAY_MS=350
MAX_RETRIES=4
TIMEOUT_MS=25000
USER_AGENT=Mozilla/5.0 ...
```

Параметры:
- `MANGALIB_COOKIES` - строка cookies, если API/сервер изображений требуют сессию.
- `API_BASE` - базовый URL API.
- `IMAGE_HOST` - принудительный хост изображений (если не брать из `/constants`).
- `REQUEST_DELAY_MS` - минимальная пауза между HTTP-запросами.
- `MAX_RETRIES` - число повторов при 429/5xx/сетевых ошибках.
- `TIMEOUT_MS` - таймаут одного запроса.
- `USER_AGENT` - User-Agent для API и скачивания картинок.

## Команды

### 1) Показать список глав

```bash
mldl list "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663"
```

JSON-режим:

```bash
mldl list "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" --json
```

### 2) Скачать одну главу

```bash
mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" \
  --chapter 1 \
  --format cbz
```

### 3) Скачать диапазон глав

```bash
mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" \
  --range 10-25 \
  --format folder
```

### 4) Скачать все главы

```bash
mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" \
  --all \
  --format pdf

# несколько форматов сразу
mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" \
  --all \
  --format cbz pdf

# вся манга в одном cbz
mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" \
  --all \
  --format cbz-all-in-one
```

## Полезные параметры

```bash
mldl download "<URL>" --all \
  --format cbz \
  --parallel-pages 2 \
  --delay-ms 600 \
  --max-retries 5 \
  --branch first \
  --keep-pages
```

- `--parallel-pages` - количество параллельных загрузок страниц.
- `--delay-ms` - лимит скорости (чем выше, тем безопаснее).
- `--format` - можно передавать сразу несколько форматов: `--format cbz pdf`.
- Папки фиксированы:
  - временные и промежуточные файлы - `cache/`,
  - полностью успешные `cbz`-загрузки - `downloads/`.
- `--branch`:
  - `first` - первая ветка перевода,
  - `last` - последняя ветка перевода.
- `--keep-pages` - сохранять исходные картинки при экспорте в `cbz`/`pdf`/`cbz-all-in-one`.

## Структура выходных данных

Пример для `--format cbz`:

```text
downloads/
  18743--yuusha-goikkou-no-kaerimichi_Возвращение героев домой - 18743/
    0001_v1_c1_Возвращение героев домой Сингл.cbz
    0002_v1_c2_....cbz
```

Пример для `--format cbz-all-in-one`:

```text
downloads/
  18743--yuusha-goikkou-no-kaerimichi_Возвращение героев домой - 18743/
    Возвращение героев домой (18743).cbz
```

Пример для `--format folder`:

```text
cache/
  18743--yuusha-goikkou-no-kaerimichi_Возвращение героев домой/
    pages/
      0001_v1_c1_Возвращение героев домой Сингл/
        0001.png
        0002.png
        ...
```

## Обработка ошибок

Приложение обрабатывает типовые сценарии:
- некорректная ссылка (не найден `/manga/{slug}`),
- тайтл/глава не найдены (404 / `Not Found`),
- блокировка запросов (403/1020),
- пустой список глав,
- ошибки сети и временные ошибки сервера (ретраи).

Если видите частые 403/429:
- увеличьте `--delay-ms` (например, 600-1200),
- уменьшите `--parallel-pages` до 1-2,
- задайте актуальные cookies в `MANGALIB_COOKIES`,
- проверьте `Referer`/`User-Agent` (по умолчанию уже выставляются).

## Ограничения

- API не является официально документированным публичным контрактом и может измениться.
- Для некоторых тайтлов/веток может потребоваться авторизованная сессия.
- Структура глав и веток перевода зависит от данных источника.

## Быстрый старт

```bash
pip install -e .
mldl list "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663"
mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" --all --format cbz
mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" --all --format cbz pdf
```
