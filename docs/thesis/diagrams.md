# Диаграммы «ЖД Компас»

Диаграммы в формате Mermaid: GitHub показывает их прямо на странице файла. Для записки — вставить код на [mermaid.live](https://mermaid.live) и выгрузить PNG или SVG.

## 1. Варианты использования

```mermaid
flowchart LR
    user(["Посетитель"])
    admin(["Администратор"])
    operator(["Оператор"])
    scheduler(["Расписание<br/>(воркер)"])

    subgraph site["Сайт"]
        UC1["Найти поезда<br/>между городами на дату"]
        UC2["Сравнить цены площадок<br/>и тариф РЖД"]
        UC3["Обновить цены<br/>(синхронизация по кнопке)"]
        UC4["Отфильтровать и отсортировать"]
        UC5["Посмотреть историю цены поезда"]
        UC6["Посмотреть календарь цен направления"]
        UC7["Посмотреть аналитику площадок"]
        UC8["Перейти на площадку<br/>для покупки"]
    end

    subgraph panel["Админка"]
        UC9["Следить за сбором<br/>(сводка, задания, ошибки)"]
        UC10["Синхронизировать направление<br/>на неделю"]
        UC11["Вести справочники:<br/>города, вокзалы, направления"]
        UC12["Включать и выключать<br/>площадки и расписание"]
        UC13["Найти коды города<br/>у площадок"]
    end

    UC14["Собрать цены по направлениям<br/>на 30 дней вперёд"]

    user --> UC1 & UC2 & UC3 & UC4 & UC5 & UC6 & UC7 & UC8
    operator --> UC9 & UC10 & UC11
    admin --> UC9 & UC10 & UC11 & UC12 & UC13
    scheduler --> UC14
```

## 2. Компоненты

```mermaid
flowchart TB
    browser["Браузер посетителя<br/>htmx, Chart.js"]

    subgraph web["Контейнер web: Django + Gunicorn"]
        views["apps.web<br/>страницы, кнопка «Обновить»,<br/>переходы на площадки"]
        analytics["apps.analytics<br/>отчёт по площадкам,<br/>сверка, показатели"]
        adminapp["Админка (django-unfold)<br/>сводка, действия"]
        services["apps.sync.services<br/>постановка заданий"]
    end

    subgraph worker["Контейнер worker"]
        loop["apps.sync.worker<br/>очередь, 3 слота"]
        sched["apps.sync.scheduler<br/>фоновое расписание"]
        ingest["apps.sync.ingest<br/>склейка рейсов, запись снимков"]
        subgraph scraper["Пакет scraper (без Django)"]
            runner["Runner<br/>повторы, тайм-ауты"]
            throttle["Throttle<br/>паузы, лимиты, охлаждение"]
            adapters["Адаптеры<br/>Туту · OneTwoTrip · Aviakassa"]
            storage["Хранилище сырых ответов"]
        end
    end

    db[("PostgreSQL<br/>справочники, рейсы, снимки цен,<br/>задания, кэш страниц")]
    sellers["API площадок<br/>tutu.ru · onetwotrip.com · aviakassa.com"]
    backup["Контейнер backup<br/>pg_dump раз в сутки"]

    browser -->|HTTP| views
    views --> services --> db
    views --> analytics --> db
    adminapp --> db
    loop -->|SELECT … FOR UPDATE SKIP LOCKED| db
    sched --> db
    loop --> runner --> throttle
    runner --> adapters -->|HTTPS, JSON| sellers
    runner --> storage
    loop --> ingest --> db
    backup --> db
```

## 3. Развёртывание

```mermaid
flowchart TB
    subgraph dev["ПК разработчика (Windows, Docker Desktop)"]
        code["Код, тесты, локальный Docker"]
    end
    github["GitHub<br/>репозиторий + Actions (CI: ruff, pytest)"]
    subgraph vps["VPS HOSTKEY, Подольск: Ubuntu 24.04, 2 vCPU, 2 ГБ"]
        subgraph compose["Docker Compose"]
            webc["web<br/>Gunicorn, 4 процесса<br/>127.0.0.1:8000"]
            workerc["worker<br/>воркер + расписание"]
            dbc[("db<br/>PostgreSQL 16")]
            backupc["backup<br/>pg_dump, 7 копий"]
        end
        vol1[("том pgdata")]
        vol2[("том scraper-data<br/>сырые ответы, состояние лимитов")]
        dir1[("/opt/railcompas-backups")]
    end
    sellers["Площадки"]

    code -->|git push| github
    github -->|git pull, deploy.sh| compose
    webc --> dbc
    workerc --> dbc
    workerc -->|HTTPS| sellers
    backupc --> dbc
    dbc --- vol1
    workerc --- vol2
    backupc --- dir1
```

После покупки домена добавляется nginx с сертификатом Let's Encrypt перед контейнером web (фаза 14).

## 4. Последовательность: синхронизация по кнопке

```mermaid
sequenceDiagram
    actor U as Посетитель
    participant W as web (Django)
    participant DB as PostgreSQL
    participant K as worker
    participant S as Площадки

    U->>W: POST /r/откуда/куда/дата/sync/
    W->>DB: есть ли активное задание на маршрут и дату?
    alt данные свежее 5 минут
        W-->>U: «Цены только что обновлены»
    else задание уже идёт
        W-->>U: панель прогресса (присоединение к заданию)
    else
        W->>DB: SyncJob (приоритет 0) + SyncTask на каждую площадку
        W-->>U: панель прогресса, опрос каждую секунду
    end
    K->>DB: взять задание (FOR UPDATE SKIP LOCKED)
    par каждая площадка
        K->>K: Throttle: пауза, лимит, нет ли охлаждения
        K->>S: запрос выдачи на дату
        S-->>K: JSON
        K->>K: разбор, проверка, нормализация
        K->>DB: рейсы, вокзалы, снимки цен, статус задачи
    end
    K->>DB: статус задания: done / partial / failed
    U->>W: GET /sync/<id>/ (опрос)
    W-->>U: HX-Refresh — страница с новыми ценами
```

## 5. Модель данных (ER)

```mermaid
erDiagram
    City ||--o{ Station : "вокзалы"
    City ||--o{ SourceCity : "коды у площадок"
    Source ||--o{ SourceCity : ""
    City ||--o{ Route : "откуда"
    City ||--o{ Route : "куда"
    Route ||--o{ Trip : "рейсы"
    Station |o--o{ Trip : "вокзалы отправления и прибытия"
    Route ||--o{ SyncJob : "задания"
    SyncJob ||--|{ SyncTask : "задача на площадку"
    Source ||--o{ SyncTask : ""
    Trip ||--o{ PriceSnapshot : "снимки цен"
    Source ||--o{ PriceSnapshot : ""
    SyncTask ||--o{ PriceSnapshot : "получены задачей"
    Trip ||--o{ ClickOut : "переходы"
    Source ||--o{ ClickOut : ""

    City { string name string slug string timezone bool is_active }
    Station { string name json aliases string express_code bool is_verified }
    Source { string code string name bool is_active bool is_reference int priority int min_interval_sec int daily_budget }
    SourceCity { string external_id string url_slug }
    Route { string slug bool is_scheduled int horizon_days int search_count datetime last_searched_at }
    Trip { string train_number json alt_numbers date departure_date datetime departure_at datetime arrival_at int duration_min }
    PriceSnapshot { string car_class decimal price decimal price_old int seats string url json extras datetime collected_at }
    SyncJob { date travel_date string trigger int priority string status datetime created_at datetime finished_at }
    SyncTask { date travel_date string status int offers_count int attempts int duration_ms json warnings string raw_ref }
    ClickOut { string car_class decimal price_shown bool was_cheapest datetime created_at }
```

Ограничения: у `Route` пара (откуда, куда) уникальна и не может вести в тот же город; у `Trip` уникален ключ (маршрут, номер поезда, дата отправления); активное задание (`queued`, `running`) на маршрут и дату — только одно (частичный уникальный индекс); снимки цен только добавляются.

## 6. Состояния задания и задачи

```mermaid
stateDiagram-v2
    direction LR
    state "Задание (SyncJob)" as job {
        [*] --> queued
        queued --> running: воркер взял
        running --> done: все площадки ответили
        running --> partial: часть площадок не ответила
        running --> failed: ни одна не ответила
        done --> [*]
        partial --> [*]
        failed --> [*]
    }
```

```mermaid
stateDiagram-v2
    direction LR
    state "Задача площадки (SyncTask)" as task {
        [*] --> pending
        pending --> running
        running --> skipped: дневной лимит запросов исчерпан
        running --> ok: есть предложения
        running --> empty: поездов нет
        running --> blocked: капча, 403/429 → охлаждение
        running --> timeout
        running --> network: после 3 повторов
        running --> layout_changed: формат ответа изменился
        running --> invalid: большинство строк не прошли проверку
        running --> error: сбой адаптера или задачу бросил упавший воркер
    }
```

Задание, брошенное упавшим воркером, закрывается при следующем старте: его незавершённые задачи получают `error`, итоговый статус задания считается по общему правилу.

## 7. Классы модуля сбора

```mermaid
classDiagram
    class SourceAdapter {
        <<abstract>>
        +code: str
        +headers: dict
        +fetch(ctx, request) RawCapture
        +parse(capture, request) ParseResult
        +offer_url(request) str
    }
    class TutuAdapter
    class OneTwoTripAdapter
    class AviakassaAdapter
    SourceAdapter <|-- TutuAdapter
    SourceAdapter <|-- OneTwoTripAdapter
    SourceAdapter <|-- AviakassaAdapter

    class Runner {
        +run(adapter, request, priority) ScrapeResult
        -_fetch_with_retries()
        -_judge(parsed, request)
    }
    class Throttle {
        +configure(source, limits)
        +acquire(source, priority)
        +start_cooldown(source, minutes) timedelta
        +record_success(source)
        +remaining(source) int
    }
    class FetchContext {
        +http: AsyncClient
        +payloads: list
        +get_json(url) Any
        +post_json(url, body) Any
    }
    class ScrapeRequest {
        source
        origin: CityRef
        destination: CityRef
        travel_date
    }
    class RawOffer {
        train_number
        departure_at
        arrival_at
        car_class
        price
        seats
        extras
    }
    class ParseResult {
        offers: list~RawOffer~
        reference_offers: list~RawOffer~
        warnings
        is_empty
    }
    class ScrapeResult {
        status
        offers
        reference_offers
        attempts
        duration_ms
        raw_ref
    }

    Runner --> Throttle
    Runner --> SourceAdapter
    Runner ..> FetchContext : создаёт
    SourceAdapter ..> FetchContext : использует
    SourceAdapter ..> ParseResult : возвращает
    ParseResult o-- RawOffer
    Runner ..> ScrapeResult : возвращает
    SourceAdapter ..> ScrapeRequest
```
