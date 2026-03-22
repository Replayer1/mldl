# mldl - CLI-загрузчик манги (MangaLib)

`mldl` - это консольная утилита для скачивания глав по прямой ссылке на тайтл.

Простыми словами: вы даете ссылку на мангу, приложение получает список глав,
скачивает страницы и сохраняет результат в удобном формате.

Поддерживаются сайты:
- `mangalib.me`
- `mangalib.org`
- `mangalist.org`
- `slashlib.me` / `slashlib.org`
- `ranobelib.me` / `ranobelib.org`
- `hentailib.me` / `hentailib.org`
- `web.usagi.one`

> Важно: используйте инструмент только для контента, который вы имеете право скачивать.

---

## Что умеет приложение

- Показать список глав (`list`)
- Скачать:
  - одну главу (`--chapter`)
  - диапазон (`--range`)
  - все главы (`--all`)
- Сохранить в форматах:
  - `folder` (папка с картинками)
  - `cbz`
  - `pdf`
  - `cbz-all-in-one` (все выбранные главы в один `.cbz`)
- Экспорт сразу в несколько форматов (например `--format cbz pdf`)
- Работать с токеном/куками через `.env` или прямо из команды (`--auth-token`)
- Ограничивать скорость, делать ретраи и качать страницы параллельно

---

## Как это работает

1. Вы передаете ссылку вида:
   `https://mangalib.me/ru/manga/18743--slug?ui=...`
2. Приложение извлекает `slug` и определяет сайт.
3. Идет запрос к источнику за:
   - метаданными тайтла,
   - списком глав,
   - страницами выбранных глав,
   - хостом для загрузки изображений.
4. Страницы скачиваются с лимитом скорости и повторными попытками.
5. Результат сохраняется в выбранный формат.

Для разных сайтов внутри используются разные адаптеры:
- MangaLib-совместимые домены: API-запросы.
- `web.usagi.one`: чтение HTML-страниц тайтла/главы и извлечение ссылок на изображения.

---

## Требования

- Python 3.10+

## Структура проекта

В корне используются три рабочие папки:
- `app/` - весь код приложения, тесты, документация
- `cache/` - временные файлы и промежуточные результаты
- `downloads/` - готовые загруженные файлы

Для запуска из корня используется мини-скрипт `./mldl`.

---

## Установка

### Вариант 1 (рекомендуется): editable-установка

```bash
pip install -e app
```

После этого доступна команда:

```bash
mldl --help
```

### Вариант 2: без установки команды

```bash
PYTHONPATH=app/src python -m mldl --help
```

### Вариант 3: мини-скрипт `./mldl` (из корня проекта)

В репозитории есть удобный лаунчер `./mldl`.
Он автоматически выставляет `PYTHONPATH=app/src` и запускает `python -m mldl`.

Примеры:

```bash
./mldl --help
./mldl list "<URL>"
./mldl download "<URL>" --chapter 1 --format cbz
```

Если скрипт не запускается, дайте права:

```bash
chmod +x ./mldl
```

---

## Быстрый старт

```bash
# 1) Показать главы
mldl list "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663"

# пример для UsagiOne
mldl list "https://web.usagi.one/two_people_s_time"

# то же самое через мини-скрипт
./mldl list "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663"

# 2) Скачать одну главу в cbz
mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" \
  --chapter 1 \
  --format cbz

# 3) Скачать ту же главу в pdf
mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" \
  --chapter 1 \
  --format pdf
```

---

## Настройка доступа (.env)

Создайте файл `.env` в корне проекта (можно взять шаблон из `app/.env.example`).

```env
MANGALIB_COOKIES=
MANGALIB_AUTHORIZATION=
API_BASE=https://api.cdnlibs.org/api
IMAGE_HOST=
REQUEST_DELAY_MS=600
MAX_RETRIES=4
TIMEOUT_MS=25000
USE_CLOUDSCRAPER=1
USER_AGENT=Mozilla/5.0 ...
```

### Что лучше использовать: токен или куки?

- Лучше: `MANGALIB_AUTHORIZATION=Bearer ...`
- Если токен отдельно не передаете, приложение попробует взять `access_token`
  из `MANGALIB_COOKIES` автоматически.

### Можно передать токен прямо в команде

```bash
mldl list "<URL>" --auth-token "Bearer ..."
```

`--auth-token` имеет приоритет над значением из `.env`.

---

## Как получить токен/куки (простым языком)

1. Откройте сайт в браузере и войдите в аккаунт.
2. Нажмите `F12` -> вкладка `Network`.
3. Обновите страницу (`F5`).
4. Откройте любой API-запрос (`api.cdnlibs.org` или `/api/...`).
5. Скопируйте:
   - либо заголовок `Authorization: Bearer ...`
   - либо строку `Cookie: ...` целиком.

Дальше вставьте в `.env`.

> Важно: токен и куки - это доступ к вашей сессии. Не публикуйте их.

---

## Команды

## `mldl list`

Показывает список глав и `item_number`, который нужен для `--chapter` и `--range`.

Форматы ссылок:
- MangaLib и зеркала: `https://.../manga/{id--slug}`
- UsagiOne: `https://web.usagi.one/{slug}`

```bash
mldl list "<URL>"
```

JSON-режим:

```bash
mldl list "<URL>" --json
```

С токеном в команде:

```bash
mldl list "<URL>" --auth-token "Bearer ..."
```

### Полезные опции `list`

- `--delay-ms` - пауза между запросами
- `--max-retries` - повторы при временных ошибках
- `--timeout-ms` - таймаут запроса
- `--auth-token` - токен авторизации

---

## `mldl download`

Скачивает выбранные главы.

### Выбор глав

Нужно указать ровно один режим:

- `--chapter N`
- `--range A-B`
- `--all`

### Форматы

- `folder`
- `cbz`
- `pdf`
- `cbz-all-in-one`

Можно сразу несколько: `--format cbz pdf`.

---

## Примеры по сценариям

### Сценарий 1: скачать одну главу в cbz

```bash
mldl download "<URL>" --chapter 1 --format cbz
```

Для UsagiOne URL выглядит так:

```bash
mldl download "https://web.usagi.one/two_people_s_time" --chapter 1 --format cbz
```

### Сценарий 2: скачать одну главу в pdf

```bash
mldl download "<URL>" --chapter 1 --format pdf
```

### Сценарий 3: скачать диапазон в папки с картинками

```bash
mldl download "<URL>" --range 10-15 --format folder
```

### Сценарий 4: скачать все главы сразу в два формата

```bash
mldl download "<URL>" --all --format cbz pdf
```

### Сценарий 5: все главы в один общий cbz

```bash
mldl download "<URL>" --all --format cbz-all-in-one
```

### Сценарий 6: медленный и аккуратный режим (меньше шансов на блок)

```bash
mldl download "<URL>" --all \
  --format cbz \
  --parallel-pages 1 \
  --delay-ms 900 \
  --max-retries 5
```

### Сценарий 7: скачать с токеном в самой команде

```bash
mldl download "<URL>" \
  --chapter 1 \
  --format cbz \
  --auth-token "Bearer ..."
```

### Сценарий 8: выбрать другую ветку перевода

```bash
mldl download "<URL>" --chapter 1 --format cbz --branch last
```

### Сценарий 9: не удалять страницы после сборки

```bash
mldl download "<URL>" --chapter 1 --format cbz --keep-pages
```

### Сценарий 10: UsagiOne, диапазон глав в pdf

```bash
mldl download "https://web.usagi.one/two_people_s_time" --range 1-3 --format pdf
```

---

## Полезные параметры `download`

- `--format ...` - один или несколько форматов
- `--parallel-pages N` - сколько страниц качать одновременно
- `--delay-ms N` - пауза между запросами
- `--max-retries N` - число повторов
- `--timeout-ms N` - таймаут запроса
- `--branch first|last` - какую ветку перевода брать
- `--keep-pages` - сохранить исходные картинки
- `--image-host HOST` - вручную задать хост изображений
- `--auth-token "Bearer ..."` - передать токен напрямую

---

## Куда сохраняются файлы

По умолчанию используются две папки:

- `cache/` - временные и промежуточные файлы
- `downloads/` - готовые `cbz` (при полностью успешной cbz-загрузке)

Примеры:

```text
downloads/
  Название - Title - 18743/
    title-1-chapter-name.cbz
```

```text
cache/
  Название - Title - 18743/
    pages/
      0001_v1_c1_.../
        0001.jpg
        0002.jpg
    pdf/
      0001_v1_c1_....pdf
```

---

## Типичные ошибки и что делать

### Ошибка `Блокировка запросов (403/1020)`

Что попробовать:
- проверить, что токен/куки актуальны
- увеличить `--delay-ms` (например 700-1200)
- уменьшить `--parallel-pages` до 1-2
- включить `USE_CLOUDSCRAPER=1`
- попробовать другой IP/VPN

### Ошибка `Ресурс не найден`

- проверьте правильность ссылки
- убедитесь, что в URL есть путь `/manga/{id--slug}`
- для UsagiOne проверьте формат `https://web.usagi.one/{slug}`
- проверьте, что домен поддерживается

### Пустой список глав

- чаще всего это вопрос авторизации
- добавьте токен (`MANGALIB_AUTHORIZATION`) или актуальные куки

---

## Коды выхода (для скриптов)

- `0` - успех
- `2` - ошибка URL
- `3` - ошибка выбора глав
- `4` - блокировка запросов
- `5` - ошибка API
- `6` - прочая ошибка приложения
- `7` - часть глав не удалось скачать/конвертировать
- `130` - прервано пользователем (`Ctrl+C`)

---

## Ограничения

- API может меняться без предупреждения.
- На некоторых тайтлах нужна авторизованная сессия.
- Защита сайта может блокировать запросы даже при валидном токене.

---

## Короткий набор команд для проверки

```bash
# Проверить, что CLI доступен
mldl --help

# Проверить мини-скрипт из корня проекта
./mldl --help

# Проверить список глав
mldl list "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663"

# Проверить список глав (UsagiOne)
mldl list "https://web.usagi.one/two_people_s_time"

# Скачать 1 главу в cbz
mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" --chapter 1 --format cbz

# Скачать 1 главу в pdf
mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" --chapter 1 --format pdf
```
