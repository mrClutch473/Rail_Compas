# Архитектура «ЖД Компас»

Сжатое описание для работы. Решения и их причины — [DECISIONS.md](DECISIONS.md).

## Продукт в двух фразах

Сравнение цен одного и того же поезда на разных площадках продажи ЖД билетов (Туту, OneTwoTrip, Aviakassa) и тарифа перевозчика (из OneTwoTrip). OneTwoTrip с сервера закрыт капчей лимитера на подсеть, поэтому собирается с ПК автора и импортируется (D-35): `Source.collected_on_server = False` — сервер не опрашивает, на сайте площадка есть только при данных не старше `max_age_hours`. Пользователь ищет «откуда → куда → дата», видит поезда, классы вагонов и цены каждой площадки, может синхронизировать данные прямо сейчас и уйти на площадку за покупкой.

## Сервисы

Всё на одном сервере, Docker Compose. Локально — тот же compose.

| Сервис | Что делает |
|---|---|
| `web` | Django: сайт, админка, постановка заданий синхронизации. Gunicorn в prod (4 процесса без потоков). Кэш — таблица `django_cache` в Postgres, общая с воркером (`apps/core/cache.py`, D-33) |
| `worker` | `manage.py run_worker`: очередь заданий, расписание, адаптеры (httpx, без браузера), запись в БД, сигнал «жив» раз в минуту, прогрев кэша отчётов раз в 5 мин |
| `db` | PostgreSQL 16: данные и очередь |
| `backup` (prod) | `pg_dump` раз в сутки в `/opt/railcompas-backups`, 7 копий (`deploy/backup.sh`) |
| `nginx` (prod) | https://railcompas.ru: TLS Let's Encrypt, редирект http/www, прокси на web (адрес по DNS Docker на каждый запрос), настоящий адрес посетителя в `X-Forwarded-For` |
| `certbot` (prod) | Продление сертификата раз в 12 ч |

Образ один на `web` и `worker`: сборка CSS (Tailwind CLI) + `python:3.13-slim`, без браузера (D-28). Сервер: HOSTKEY, Подольск, 2 vCPU / 2 ГБ + 2 ГБ swap, `/opt/railcompas`. Локально БД на порту 5433.

## Код

```
config/              settings/{base,dev,prod,test}.py, urls
apps/core/           перечисления, кэш (cache.py: cached/refresh, сигнал воркера), команды setup_roles, loadtest, clear_cache
apps/catalog/        City, Station, Source, SourceCity, Route; lookup.py (коды города у площадок)
apps/offers/         Trip, PriceSnapshot, selectors (выдача, история, свежесть)
apps/sync/           SyncJob, SyncTask, services (request_sync), worker, scheduler, ingest; команды run_worker, sync, schedule
apps/web/            страницы, htmx-фрагменты, ClickOut, presenters, templatetags, dashboard (админка), health, warm; команда preflight
apps/analytics/      отчёт по площадкам (services), сверка (verification), показатели для ВКР (thesis); команды price_report, verification_sheet/score, thesis_stats
scraper/             БЕЗ Django: adapters/{base,tutu,onetwotrip,aviakassa}, transport, runner, throttle, storage, normalize, validate, schemas, errors, refs, lookup, cli, recon/
assets/css/          исходник Tailwind (app.css, токены тем)
templates/, static/  dist/ (собранный CSS), vendor/ (htmx, Chart.js), js/, css/admin.css, img/
seed/                YAML справочников
deploy/              docker-compose.prod.yml, deploy.sh, backup.sh, restore_check.sh, pull_backup.ps1, restore_local.ps1
tools/               screenshots.py (Playwright)
tests/               scraper/ (fixtures/<source>/), e2e/ (Playwright, -m e2e), остальное — приложения
docs/thesis/         материалы для записки: тесты, диаграммы, показатели, скриншоты, защита
recon/, data/, backups/  дампы разведки, сырые ответы, копии базы (не в git)
```

Граница: `scraper` получает `ScrapeRequest` и возвращает `ScrapeResult` (pydantic), про БД ничего не знает. `apps/sync` переводит модели Django в запрос и записывает результат.

## Синхронизация

### Поток

```
кнопка / автозапуск / расписание / админка
  → request_sync(route, date, trigger)
      если есть SyncJob(queued|running) на route+date → вернуть его
      если все площадки успешно синхронизированы < 5 мин назад → не создавать (cooldown)
      иначе SyncJob(queued) + SyncTask(pending) на каждую активную площадку
  → worker забирает job: SELECT ... FOR UPDATE SKIP LOCKED, порядок priority, created_at
  → задачи площадок параллельно; к одной площадке строго одна загрузка за раз + пауза
      scraper: fetch → raw → parse → normalize → validate → ScrapeResult
      ingest: одна транзакция на SyncTask: Trip get_or_create, Station по псевдонимам, PriceSnapshot пачкой
  → job done / partial / failed
страница опрашивает /sync/<job>/ каждую секунду (htmx) → по окончании HX-Refresh перерисовывает выдачу
```

### Приоритеты и лимиты

| Параметр | Значение по умолчанию |
|---|---|
| Приоритет | user 0 > admin 10 > schedule 50 |
| Cooldown маршрут+дата | 5 мин |
| Слотов заданий в воркере | 3 |
| Тайм-аут задачи площадки | 45 с; задания — 3 мин |
| Пауза между загрузками площадки | Туту и Aviakassa 3 с, OneTwoTrip 12 с (+0–50% случайно), в `Source` |
| Дневной бюджет площадки | в `Source`; расписание останавливается первым, пользователь последним |
| Кнопка с одного IP | 10 заданий / 10 мин (кэш Django, IP в БД не храним) |
| Предел очереди | 30 заданий в `queued` → «попробуйте через минуту» |
| Зависшее задание | `running` дольше 10 мин → при старте воркера незавершённые задачи `error`, задание `partial`/`failed` |

### Расписание (внутри воркера, раз в минуту)

Для `Route.is_scheduled`: даты 0–7 дней — если последняя успешная синхронизация старше 3 ч; 8–горизонт — старше 12 ч. Ставит задания с приоритетом `schedule`, в очереди не больше 10 таких. `manage.py schedule --dry-run` — что поставит и нагрузка.

### Что видит пользователь

| Состояние route+date | Показ |
|---|---|
| Никогда не синхронизировалось | Автозапуск синхронизации, индикатор по площадкам |
| Есть данные | Выдача + «обновлено N мин назад» по каждой площадке + кнопка «Синхронизировать» |
| Синхронизация идёт | Прогресс по площадкам «запрашиваем… / N предложений / временно недоступна», старая выдача остаётся видна |
| Успешно, поездов нет | «Поездов на эту дату нет» + повтор |
| Площадка упала / заблокирована | В строке статуса «временно недоступна»; её последние успешные цены остаются, пока им меньше суток |
| Данные площадки старше 24 ч | Не участвуют в сравнении (D-31), в строке статуса — время последних данных |

## Парсер (`scraper/`)

### Адаптер

```python
class SourceAdapter(ABC):
    code: ClassVar[str]
    async def fetch(self, ctx: FetchContext, req: ScrapeRequest) -> RawCapture: ...  # единственная сеть
    # ctx.http — httpx-клиент площадки (прокси, заголовки); ctx.payloads — все ответы для сырого файла
    def parse(self, raw: RawCapture, req: ScrapeRequest) -> ParseResult: ...  # чистая функция
    def offer_url(self, req: ScrapeRequest) -> str: ...
```

`parse` без сети и диска → тесты на фикстурах, `scrape replay` по сырым ответам, починка без запросов к площадке. Реестр `ADAPTERS = {"tutu": TutuAdapter, ...}`, ключ = `Source.code`.

### Способ получения

Все три площадки — прямой HTTP-запрос к внутреннему JSON API без браузера (`strategy = "api"`). Браузерный запасной путь (сеть в браузере → состояние страницы → DOM) — `FUTURE` (4.6), если площадка перестанет отвечать по API.

### Сеть

`scraper/transport.py`: `httpx.AsyncClient` на задачу, обычный UA и заголовки площадки (`adapter.headers`), тайм-аут запроса 20 с, задачи 45 с. `FetchContext.get_json/post_json` записывает каждый ответ в `payloads` (уходит в сырой файл). 403/429 или HTML с признаками капчи → `BlockedError`; не JSON → `LayoutChanged`; 5xx → `NetworkError`. Прокси: `Source.use_proxy` → случайный из `SCRAPER_PROXIES`. Браузер (Playwright) не используется — запасной путь в `FUTURE` (4.6).

### Ошибки

| Класс | Повтор | Статус задачи |
|---|---|---|
| `NetworkError` | 3 раза, 5 → 15 → 45 с | `network` |
| `FetchTimeout` | 1 раз | `timeout` |
| `BlockedError` (капча, 403/429, лимит площадки) | нет; охлаждение площадки 1 ч, подряд — 2, 4 … 24 ч (D-32); задачи в очереди к ней не уходят | `blocked` |
| `LayoutChanged` (данных нет ни одной стратегией) | нет | `layout_changed` |
| > 30% строк не прошли проверки | нет | `invalid` |
| `BudgetExhausted` (дневной лимит) | нет | `skipped` |
| Площадка сообщила «поездов нет» | — | `empty` (успех) |

Капчи не решаем никак. Признаки: SmartCaptcha, recaptcha, hcaptcha, «похожи на автоматические».

### Проверки

Строка отбрасывается с предупреждением: номер не `^\d{3}[А-ЯЁ]$`; цена вне 100–300 000 ₽; `price_old <= price`; прибытие не позже отправления; в пути < 10 мин или > 7 сут; дата отправления дальше ±1 сут от запрошенной; неизвестный класс (`unknown_car_class` с исходным текстом). Задача `invalid`, если отброшено > 30% строк. На стороне ingest: поездов меньше половины от прошлой успешной задачи → `offers_drop`.

### Отладка

Сырые ответы `data/raw/<source>/<date>/<route>_<travel>_<time>.json.gz`, 14 дней. CLI без Django и БД (ID городов из `seed/reference.yaml`): `python -m scraper one --source S --from volgograd --to moskva --date YYYY-MM-DD [--proxy] [--json]`, `replay <raw>`, `fixture <raw> <name>` → `tests/scraper/fixtures/<source>/`, `status`, `cleanup`. Разведка: `python -m scraper.recon.probe|search|shape|resolve_cities`. Сбор с ПК: `python -m scraper batch`, импорт: `manage.py import_raw` (`apps/sync/importer.py`). Django: `manage.py sync <from> <to> <date>` (фаза 6).

### Если площадка сломалась

`blocked` → увеличить паузу, уменьшить бюджет, включить прокси; постоянная капча → выключить площадку. `layout_changed`/`invalid` → `python -m scraper one` → `scraper.recon.probe` по странице площадки → сравнить с фикстурой → новая фикстура + падающий тест → правка `parse` → `replay` на свежих сырых.

## Нормализация

- **Номер поезда:** убрать `№`, пробелы, `*`; латинские двойники → кириллица (`A→А, B→В, E→Е, K→К, M→М, H→Н, O→О, P→Р, C→С, T→Т, X→Х, Y→У`), транслит (`ZH→Ж` и т.п.); верхний регистр; цифры дополнить до 3. Звёздочку (`357*С`) отбрасываем. Двойная нумерация подтверждена: одна площадка пишет `357С`, другая `358С` для одного поезда — см. склейку.
- **Класс вагона:** `seated` (сидячий, эконом, базовый), `platzkart`, `coupe`, `sv` (СВ, спальный), `lux` (люкс, мягкий, гранд). Код обслуживания (`2К`, `1Б`…) приоритетнее названия, если площадка его отдаёт. Словарь пополняется по `unknown_car_class`.
- **Цена:** `Decimal`, рубли, один взрослый. Скидка, уже применённая на витрине, учитывается; зачёркнутая → `price_old`. Кешбэк и баллы не вычитаем, в `extras`. Сбор включён или нет — свойство площадки `Source.fee_policy`.
- **Время:** площадки отдают местное время станции (проверено на Самаре и Екатеринбурге, тесты). Привязка к поясу: отправление — пояс города отправления, прибытие — города прибытия. Хранение UTC. `Trip.departure_date` — по местному времени отправления. Время в пути считаем сами.
- **Вокзал:** нижний регистр, без «вокзал», скобок, `ё→е`; поиск по `name` и `aliases` в городе; не найден → `Station(is_verified=False)`.
- **Склейка рейсов:** ключ `route + train_number + departure_date`; если не нашли — запасной: тот же маршрут, то же время отправления до минуты, номера отличаются на 1 (D-26). `Trip.alt_numbers` хранит все встреченные номера. Время отправления от разных площадок расходится > 5 мин → `time_mismatch`, приоритет у площадки с меньшим `Source.priority`.

## Модели

| Модель | Ключевые поля | Ограничения / индексы |
|---|---|---|
| `City` | name, slug, timezone (IANA), is_active | slug unique |
| `Station` | city, name, aliases (JSON list), express_code, is_verified | (city, name) unique; express_code unique, если не пустой |
| `Source` | code, name, base_url, is_active, is_reference, priority, color, fee_policy (included/excluded/unknown), price_note, min_interval_sec, daily_budget, use_proxy | code unique. `rzd_base` (`is_reference`) — тариф РЖД из `gdsCost` OneTwoTrip, хранится снимками как обычная площадка |
| `SourceCity` | source, city, external_id, url_slug | (source, city) unique |
| `Route` | origin, destination, slug, is_scheduled, horizon_days=30, search_count, last_searched_at | (origin, destination) unique, origin ≠ destination |
| `Trip` | route, train_number, alt_numbers (JSON), train_name, departure_date, departure_at, arrival_at, duration_min, origin_station, destination_station | (route, train_number, departure_date) unique; arrival > departure; idx (route, departure_date) |
| `PriceSnapshot` | trip, source, task, car_class, price, price_old, seats, url, extras, collected_at | price > 0; idx (trip, source, car_class, collected_at), idx (task) |
| `SyncJob` | route, travel_date, trigger (user/admin/schedule), priority, status (queued/running/done/partial/failed), created/started/finished_at, error | partial unique (route, travel_date) where status in (queued, running); idx (status, priority, created_at) |
| `SyncTask` | job, source, route, travel_date, status (pending/running/ok/empty/blocked/timeout/network/layout_changed/invalid/error/skipped), offers_count, attempts, duration_ms, strategy, proxy_used, error, warnings (JSON), raw_ref, finished_at | (job, source) unique; idx (source, route, travel_date, -finished_at) where status in (ok, empty) |
| `ClickOut` | trip, source, car_class, price_shown, was_cheapest, created_at | без IP и cookie |

`route` и `travel_date` в `SyncTask` продублированы ради быстрого поиска «последней успешной задачи площадки». **Текущая выдача** = снимки последней успешной (`ok`/`empty`) `SyncTask` каждой активной площадки по route+date. Класс пропал из свежей задачи → «нет мест». Снимки только добавляются.

Объём на деле (22–28.11): 13 направлений, ~13 тыс. снимков в сутки, база 51 МБ за 6 дней, копия 2,5 МБ.

## Сайт

| Адрес | Страница |
|---|---|
| `/` | Поиск (откуда/куда с автодополнением по справочнику, дата), популярные направления с ценой «от» |
| `/search/?from=&to=&date=` | Редирект на выдачу |
| `/r/<from>/<to>/<date>/` | Выдача: карточки поездов, таблица «класс × площадка», лучшая цена, выгода, свежесть, синхронизация, фильтры, лента дат |
| `/r/<from>/<to>/<date>/sync/` (POST), `/sync/<job>/` | Постановка задания (лимит 10/10 мин с IP, очередь ≤ 30), htmx-опрос; по окончании `HX-Refresh` |
| `/trip/<id>/` | Рейс: цены сейчас, график истории (Chart.js, линия на площадку, ступенчатая) |
| `/go/<snapshot>/` | 302 на площадку (только её домен) + `ClickOut` |
| `/r/<from>/<to>/` | Календарь цен направления (тепловая карта) |
| `/analytics/` | Разница цен площадок (сутки / неделя / месяц) |
| `/healthz/` | Состояние: БД, воркер, свежесть площадок (`apps/web/health.py`) |
| `/robots.txt`, `/sitemap.xml` | Для поисковиков |
| `/about/` | Как это работает, оговорки про «от» и сбор |

Маршрут создаётся при первом поиске, если хотя бы одна активная площадка знает оба города (есть `SourceCity`). Иначе «направление пока не поддерживается». Площадки без данных о городах в выдаче этого маршрута не показываются.

Вёрстка (`templates/`, `assets/css/app.css`, `static/js/app.js`, теги `apps/web/templatetags/ui.py`, представление данных `apps/web/presenters.py`): шрифты Unbounded (заголовки) + Manrope, Tailwind, цвета только токенами (светлая и тёмная тема), цифры `tabular-nums`, мобильная выдача — карточки вместо таблицы. Цвет площадки — постоянный слот по `priority` (`series`/`series_token`), одинаковый на карточке и графике. Кэш: данные и HTML карточек с ключом по времени синхронизации маршрута и даты (D-33). Форматы: `2 340 ₽`, `172 ₽ (7%)`, `среда, 3 декабря`, `15 ч 45 мин`, склонения «место/места/мест», время местное с пометкой `МСК+1` при отличии. Фильтры: класс, отправление (ночь/утро/день/вечер), время в пути, только с местами; сортировка: цена, отправление, время в пути, выгода; всё в адресе. ≤ 10 SQL на страницу.

## Админка

Тема django-unfold, настройки в `UNFOLD` (base.py), дашборд — `apps/web/dashboard.py` + `templates/admin/index.html`, стили — `static/css/admin.css`. Дашборд: состояние площадок (успешность за 24 ч, последняя успешная, охлаждение из текста ошибки), очередь и воркер, задания за сутки, переходы, «требует внимания». Действия: синхронизировать направление на 7 дней, повторить задание, расписание и площадки вкл/выкл, подтвердить или объединить вокзалы, найти ID города у площадок (`apps/catalog/lookup.py` → `scraper/lookup.py`). Снимки и переходы только для чтения. Роль «Оператор» — `manage.py setup_roles`. Адрес админки из `DJANGO_ADMIN_URL`.

## Окружение и prod

Сервер (с 22.11.2026): `/opt/railcompas` (git clone), `.env` с секретами только на сервере (права 600), `sh deploy/deploy.sh` обновляет. Сайт на `127.0.0.1:8000` — смотреть через SSH-туннель, наружу откроется с доменом и HTTPS (фаза 14). Дампы разведки — `/opt/railcompas-recon`.


Переменные: `DJANGO_SETTINGS_MODULE`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_ADMIN_URL`, `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SECURE_COOKIES`, `DJANGO_HSTS_SECONDS` (после HTTPS — включить), `DATABASE_URL`, `POSTGRES_PASSWORD`, `SCHEDULER_ENABLED`, `WORKER_SLOTS`, `SCRAPER_PROXIES`, `BACKUP_DIR`. Секреты только в `.env` (не в git, не в чат).

Prod сейчас: https://railcompas.ru, Ubuntu 24.04, SSH только по ключу, ufw (входящие: 22, 80, 443), compose (`web` Gunicorn 4 процесса на 127.0.0.1:8000 с healthcheck, `worker` с расписанием, `db` без внешнего порта, `backup`), лимиты памяти, ротация логов, `deploy.sh` перезапускает себя после `git pull`, мигрирует, создаёт таблицу кэша, чистит кэш. Копии: `restore_check.sh` (на сервере), `pull_backup.ps1` + `restore_local.ps1` (у автора). Первый сертификат — `deploy/issue_certificate.sh` (он же включает HTTPS-настройки Django в `.env`). Осталось: внешний мониторинг `/healthz/`.

## Тестирование

- `pytest` (+ pytest-django, factory_boy, time-machine), без сети: ответы площадок — сохранённые фикстуры, сетевой слой — подставной сервер `httpx.MockTransport`. CI (GitHub Actions): ruff, pytest, покрытие ≥ 85%.
- Фикстуры площадок (`tests/scraper/fixtures/`): обычный день, пустой, ночной поезд, часовые пояса, двойные номера, ответы, сверенные с сайтами.
- Воркер — с подменёнными адаптерами. E2E — Playwright по своему сайту (`pytest -m e2e`, в CI не входят).
- Сверка с сайтами — `verification_sheet` / `verification_score`, нагрузка — `loadtest`, таблица для записки — `docs/thesis/functional_tests.md`.

## Код

Английский, аннотации типов, `ruff` (E, F, W, I, B, UP, DJ, SIM, RUF), строка 100. Комментарии только «почему», без шапок и пересказа кода. Логика: `selectors.py` (чтение), `services.py` (запись), представления тонкие. Деньги `Decimal`, время с поясом. Git: работа в `main` крупными коммитами, Conventional Commits на английском; сервер обновляется `git pull` через `deploy.sh`.
