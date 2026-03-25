mldl - CLI-загрузчик манги (MangaLib + Usagi)
===============================================

Описание
--------
mldl - консольное приложение для скачивания глав манги по прямой ссылке на тайтл.

Приложение умеет:
- получать список глав;
- скачивать страницы выбранных глав;
- экспортировать результат в форматы folder, cbz, pdf и cbz-all-in-one.

Поддерживаемые источники:
- mangalib.me
- mangalib.org
- mangalist.org
- slashlib.me / slashlib.org
- ranobelib.me / ranobelib.org
- hentailib.me / hentailib.org
- web.usagi.one

Используйте инструмент только для контента, который вы имеете право скачивать.


1) Зависимости
--------------

1.1 Общие (Linux и Windows)
- Python 3.10+
- pip

Python-пакеты (ставятся автоматически):
- requests>=2.31
- Pillow>=10.0
- cloudscraper>=1.2.71

Опционально для разработки:
- pytest>=8.0

1.2 Linux
- Python 3.10+
- python3-venv
- bash (для запуска лаунчера ./mldl)
- git (при установке из репозитория)

1.3 Windows
- Python 3.10+ (желательно с Add to PATH)
- PowerShell или CMD
- git (если клонируете репозиторий)

Важно:
- скрипт ./mldl рассчитан на Unix-среду;
- в Windows запускайте через mldl (после pip install -e app) или python -m mldl.


2) Установка для Linux (step by step)
-------------------------------------

Шаг 1. Проверить версию Python
  python3 --version

Шаг 2. Создать и активировать виртуальное окружение
  python3 -m venv .venv
  source .venv/bin/activate

Шаг 3. Обновить pip
  python -m pip install --upgrade pip

Шаг 4. Установить приложение
  pip install -e app

Шаг 5. Создать .env в корне проекта
  (можно взять шаблон из app/.env.example)

Пример .env:
  MANGALIB_COOKIES=
  MANGALIB_AUTHORIZATION=
  API_BASE=https://api.cdnlibs.org/api
  IMAGE_HOST=
  REQUEST_DELAY_MS=350
  MAX_RETRIES=4
  TIMEOUT_MS=25000
  USE_CLOUDSCRAPER=1
  USER_AGENT=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36

Шаг 6. Проверить запуск
  mldl --help

Дополнительно (лаунчер из корня):
  chmod +x ./mldl
  ./mldl --help


3) Установка для Windows (step by step)
---------------------------------------

Команды ниже для PowerShell.

Шаг 1. Проверить Python
  py --version

Шаг 2. Создать и активировать виртуальное окружение
  py -3 -m venv .venv
  .\.venv\Scripts\Activate.ps1

Если блокируется активация:
  Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

Шаг 3. Обновить pip
  python -m pip install --upgrade pip

Шаг 4. Установить приложение
  pip install -e .\app

Шаг 5. Создать .env в корне проекта по шаблону app/.env.example

Шаг 6. Проверить запуск
  mldl --help

Альтернатива без установки entry-point:
  $env:PYTHONPATH = "app/src"
  python -m mldl --help


4) Инструкция к использованию
-----------------------------

Базовый синтаксис:
  mldl <команда> [параметры]

Главные команды:
- mldl list <URL>
- mldl download <URL> ...

Поддерживаемые форматы URL:
- MangaLib-совместимые: https://<host>/.../manga/{id--slug}
- Usagi: https://web.usagi.one/{slug}


4.1 Команда list
----------------
Назначение:
- показывает список глав и item_number.

Пример:
  mldl list "<URL>"

Ключевые флаги list:
- --json
- --delay-ms <int>
- --max-retries <int>
- --timeout-ms <int>
- --auth-token <token>


4.2 Команда download
--------------------
Назначение:
- скачивает выбранные главы и экспортирует результат.

Обязательно выбрать ровно один режим:
- --chapter N
- --range A-B
- --all

Основной пример:
  mldl download "<URL>" --chapter 1 --format cbz

Основные флаги download:
- --format folder|cbz|pdf|cbz-all-in-one (можно несколько)
- --branch first|last
- --parallel-pages <int>
- --keep-pages
- --image-host <host>

Сетевые/служебные флаги (как у list):
- --delay-ms <int>
- --max-retries <int>
- --timeout-ms <int>
- --auth-token <token>


4.3 Что выводит приложение
--------------------------
list:
- название манги;
- число глав;
- таблица item_number | том | глава | название | веток.

download:
- стадия 1/2 (скачивание);
- стадия 2/2 (преобразование);
- итоговый отчет с количеством успешных/ошибочных операций;
- список созданных файлов.


5) Примеры сценариев
--------------------

Сценарий 1: Показать список глав
Команда:
  mldl list "<URL>"
Результат:
  Таблица глав с item_number для дальнейшего выбора.

Сценарий 2: Список глав в JSON
Команда:
  mldl list "<URL>" --json
Результат:
  JSON с разделами manga и chapters.

Сценарий 3: Скачать одну главу в cbz
Команда:
  mldl download "<URL>" --chapter 1 --format cbz
Результат:
  Прогресс + итоговый отчет + .cbz файл.

Сценарий 4: Скачать одну главу в pdf
Команда:
  mldl download "<URL>" --chapter 1 --format pdf
Результат:
  Прогресс + итоговый отчет + .pdf файл в cache/<manga>/pdf/.

Сценарий 5: Скачать диапазон как папки с картинками
Команда:
  mldl download "<URL>" --range 10-15 --format folder
Результат:
  Папки со страницами в cache/<manga>/pages/.

Сценарий 6: Скачать все главы в cbz и pdf
Команда:
  mldl download "<URL>" --all --format cbz pdf
Результат:
  Набор cbz/pdf, сводный отчет по всем главам.

Сценарий 7: Скачать все в один общий cbz
Команда:
  mldl download "<URL>" --all --format cbz-all-in-one
Результат:
  Один .cbz архив с папками по главам.

Сценарий 8: Осторожный режим
Команда:
  mldl download "<URL>" --all --format cbz --parallel-pages 1 --delay-ms 900 --max-retries 5
Результат:
  Более медленная, но обычно более стабильная загрузка.

Сценарий 9: Токен через флаг
Команда:
  mldl download "<URL>" --chapter 1 --format cbz --auth-token "Bearer <TOKEN>"
Результат:
  Запросы выполняются с токеном из команды (приоритет выше .env).

Сценарий 10: Usagi
Команда:
  mldl download "https://web.usagi.one/two_people_s_time" --range 1-3 --format pdf
Результат:
  Главы 1-3 скачиваются с Usagi и сохраняются в PDF.


6) Коды выхода
--------------
- 0   успех
- 2   ошибка URL
- 3   ошибка выбора глав
- 4   блокировка запросов (403/1020)
- 5   ошибка API
- 6   прочая ошибка приложения
- 7   часть глав не скачана/не сконвертирована
- 130 прервано пользователем (Ctrl+C)


7) Типичные проблемы
--------------------

Проблема: блокировка 403/1020
Что делать:
- обновить cookies/token;
- увеличить --delay-ms;
- уменьшить --parallel-pages;
- попробовать другой IP/VPN.

Проблема: ошибка URL
Что делать:
- проверить домен;
- проверить формат ссылки (/manga/{id--slug} или /{slug} для Usagi).

Проблема: пустой список глав
Что делать:
- добавить актуальные MANGALIB_COOKIES или MANGALIB_AUTHORIZATION.


8) Быстрая проверка после установки
-----------------------------------
  mldl --help
  mldl list "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663"
  mldl download "https://mangalib.me/ru/manga/18743--yuusha-goikkou-no-kaerimichi?ui=78663" --chapter 1 --format cbz
