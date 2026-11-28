"""Numbers for the thesis as Markdown: volumes, how reliable collection is, how sellers
compare, how often prices move, how well we agree with the sellers' sites."""

import statistics
from collections import Counter, defaultdict
from datetime import timedelta
from itertools import pairwise

from django.db.models import Count, Max, Min
from django.utils import timezone

from apps.catalog.models import City, Route, Source, Station
from apps.core.enums import SUCCESS_TASK_STATUSES
from apps.offers.models import PriceSnapshot, Trip
from apps.sync.models import SyncJob, SyncTask
from apps.web.models import ClickOut

from .services import Report, build_report
from .verification import read_sheet, score


def num(value, digits=1) -> str:
    """Russian style: 12 345,6"""
    text = f"{value:,.{digits}f}" if isinstance(value, float) else f"{value:,}"
    return text.replace(",", " ").replace(".", ",")


def pct(value, signed=True) -> str:
    if value is None:
        return "—"
    return (f"{value:+.1f}%" if signed else f"{value:.1f}%").replace(".", ",")


def volumes() -> list[str]:
    span = PriceSnapshot.objects.aggregate(first=Min("collected_at"), last=Max("collected_at"))
    days = (span["last"] - span["first"]).days + 1 if span["first"] else 0
    snapshots = PriceSnapshot.objects.count()
    rows = [
        ("Период сбора", f"{span['first']:%d.%m.%Y} – {span['last']:%d.%m.%Y} ({days} дн.)")
        if span["first"]
        else ("Период сбора", "—"),
        ("Городов / вокзалов", f"{City.objects.count()} / {Station.objects.count()}"),
        ("Направлений (по расписанию)", f"{Route.objects.filter(is_scheduled=True).count()}"),
        ("Рейсов", num(Trip.objects.count())),
        ("Снимков цен", num(snapshots)),
        ("Снимков в сутки, в среднем", num(round(snapshots / days)) if days else "—"),
        (
            "Заданий синхронизации / задач площадок",
            f"{num(SyncJob.objects.count())} / {num(SyncTask.objects.count())}",
        ),
        ("Переходов на площадки", num(ClickOut.objects.count())),
    ]
    return ["| Показатель | Значение |", "|---|---|", *[f"| {a} | {b} |" for a, b in rows]]


def reliability(days: int | None = None) -> list[str]:
    tasks = SyncTask.objects.exclude(finished_at=None)
    if days:
        tasks = tasks.filter(finished_at__gte=timezone.now() - timedelta(days=days))
    lines = [
        "| Площадка | Задач | Успешно | Пустой день | Блокировка | Тайм-аут / сеть "
        "| Смена формата | Медиана, с |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for source in Source.objects.filter(is_reference=False).order_by("priority"):
        own = tasks.filter(source=source)
        by = dict(own.values_list("status").annotate(n=Count("id")))
        total = sum(by.values())
        if not total:
            continue
        ok = sum(by.get(s, 0) for s in SUCCESS_TASK_STATUSES)
        durations = list(own.exclude(duration_ms=None).values_list("duration_ms", flat=True))
        median = statistics.median(durations) / 1000 if durations else 0
        lines.append(
            f"| {source.name} | {num(total)} | {pct(ok / total * 100, signed=False)} "
            f"| {by.get('empty', 0)} | {by.get('blocked', 0)} "
            f"| {by.get('timeout', 0) + by.get('network', 0)} "
            f"| {by.get('layout_changed', 0) + by.get('invalid', 0)} | {num(median)} |"
        )
    return lines


def comparison(report: Report) -> list[str]:
    lines = [
        f"Период: {report.days} дн., сравнений (один поезд, класс и момент запроса): "
        f"{num(report.comparisons)}, рейсов: {num(report.trips)}.",
        "",
        "| Площадка | Сравнений | Дешевле всех | Наценка к тарифу РЖД | Дороже лучшей цены |",
        "|---|---|---|---|---|",
    ]
    for s in report.sellers:
        lines.append(
            f"| {s.source.name} | {num(s.offers)} | {s.cheapest_share:.0f}% "
            f"| {pct(s.avg_markup)} | {pct(s.avg_over_best)} |"
        )
    lines += [
        "",
        "| Класс | Сравнений | Средняя разница, ₽ | Средняя разница, % |",
        "|---|---|---|---|",
    ]
    for c in report.classes:
        lines.append(
            f"| {c.label} | {num(c.comparisons)} | {num(round(c.avg_spread))} "
            f"| {pct(c.avg_spread_pct, signed=False)} |"
        )
    if report.max_spread is not None:
        lines += [
            "",
            f"Самая большая разница: {num(round(report.max_spread))} ₽ "
            f"({report.max_spread_label}).",
        ]
    return lines


def price_movement() -> list[str]:
    """How often a seller's price for the same train and class differs from its previous one."""
    series = defaultdict(list)
    rows = (
        PriceSnapshot.objects.filter(source__is_reference=False)
        .order_by("collected_at")
        .values_list("trip_id", "source__name", "car_class", "price")
    )
    for trip, source, car_class, price in rows.iterator():
        series[(trip, source, car_class)].append(price)

    stats = defaultdict(lambda: {"pairs": 0, "changed": 0, "ups": 0, "deltas": []})
    for (_, source, _), prices in series.items():
        s = stats[source]
        for before, after in pairwise(prices):
            s["pairs"] += 1
            if after != before:
                s["changed"] += 1
                s["ups"] += after > before
                s["deltas"].append(abs(float((after - before) / before * 100)))
    lines = [
        "| Площадка | Пар соседних замеров | Цена изменилась | Из них рост | Среднее изменение |",
        "|---|---|---|---|---|",
    ]
    for source, s in sorted(stats.items()):
        if not s["pairs"]:
            continue
        changed = s["changed"] / s["pairs"] * 100
        ups = s["ups"] / s["changed"] * 100 if s["changed"] else 0
        avg = statistics.mean(s["deltas"]) if s["deltas"] else 0
        lines.append(
            f"| {source} | {num(s['pairs'])} | {pct(changed, signed=False)} "
            f"| {pct(ups, signed=False)} | {pct(avg, signed=False)} |"
        )
    return lines


def verification(path: str) -> list[str]:
    with open(path, encoding="utf-8") as fh:
        rows = read_sheet(fh)
    result = score(rows)
    lines = [
        "| Площадка | Проверено | Цена совпала | Время совпало | Совпало всё |",
        "|---|---|---|---|---|",
    ]
    for name, s in sorted(result.by_seller.items()):
        lines.append(
            f"| {name} | {s.checked} | {s.price_ok} | {s.time_ok} | {pct(s.rate, signed=False)} |"
        )
    total = result.total
    lines.append(
        f"| **Итого** | {total.checked} | {total.price_ok} | {total.time_ok} "
        f"| **{pct(total.rate, signed=False)}** |"
    )
    reasons = Counter((r.get("note") or "цена изменилась").strip() for r in result.mismatches)
    if reasons:
        lines += ["", "Расхождения: " + "; ".join(f"{k} — {v}" for k, v in reasons.items()) + "."]
    return lines


def thesis_markdown(days: int, check: str | None, coverage: str | None) -> str:
    parts = [
        f"# Показатели «ЖД Компас» на {timezone.localdate():%d.%m.%Y}",
        "",
        "## Объём данных",
        *volumes(),
        "",
        "## Надёжность сбора (за всё время)",
        *reliability(),
        "",
        f"## Надёжность сбора (последние {days} дн.)",
        *reliability(days),
        "",
        f"## Сравнение площадок (последние {days} дн.)",
        *comparison(build_report(days)),
        "",
        "## Как часто меняются цены",
        *price_movement(),
    ]
    if check:
        parts += ["", "## Сверка с сайтами площадок", *verification(check)]
    if coverage:
        parts += ["", "## Тесты", f"Покрытие кода автотестами: {coverage}."]
    return "\n".join(parts) + "\n"
