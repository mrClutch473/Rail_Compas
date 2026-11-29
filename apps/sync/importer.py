"""Raw answers collected elsewhere (the author's PC, D-35) go through the same parsing,
checks and ingest as the server's own runs, keeping the time they were collected."""

from collections import Counter
from pathlib import Path

from django.db import transaction
from django.utils import timezone

from apps.catalog.models import City, Route, Source
from apps.core.enums import TRIGGER_PRIORITY, SyncJobStatus, SyncTaskStatus, SyncTrigger
from scraper.adapters import get_adapter
from scraper.enums import ResultStatus
from scraper.errors import BlockedError, ScrapeError
from scraper.runner import judge
from scraper.schemas import ScrapeResult
from scraper.storage import load_raw_document

from .ingest import ingest_result
from .models import SyncJob, SyncTask

SUCCESS = {ResultStatus.OK, ResultStatus.EMPTY}


def raw_files(paths: list[Path]) -> list[Path]:
    found = []
    for path in paths:
        found += sorted(path.rglob("*.json.gz")) if path.is_dir() else [path]
    return found


def raw_ref(path: Path, raw_dir: Path) -> str:
    try:
        return path.resolve().relative_to(raw_dir.resolve()).as_posix()
    except ValueError:
        return f"{path.parent.parent.name}/{path.parent.name}/{path.name}"


def import_file(path: Path, raw_dir: Path) -> str:
    """Returns what happened to the file: imported, empty, duplicate, blocked, skipped..."""
    ref = raw_ref(path, raw_dir)
    if SyncTask.objects.filter(raw_ref=ref).exists():
        return "duplicate"
    request, capture, captured_at = load_raw_document(path)
    captured_at = captured_at or timezone.now()

    source = Source.objects.filter(code=request.source).first()
    origin = City.objects.filter(slug=request.origin.slug).first()
    destination = City.objects.filter(slug=request.destination.slug).first()
    if not (source and origin and destination):
        return "unknown source or city"
    route, _ = Route.objects.get_or_create(origin=origin, destination=destination)

    try:
        parsed = get_adapter(request.source).parse(capture, request)
    except BlockedError:
        return "blocked"
    except ScrapeError as exc:
        return f"not imported: {exc.status}"
    status, warnings, error = judge(parsed, request)
    if status not in SUCCESS:
        return f"not imported: {status}"

    result = ScrapeResult(
        source=request.source,
        request=request,
        status=status,
        offers=parsed.offers,
        reference_offers=parsed.reference_offers,
        warnings=warnings,
        error=error,
        strategy=capture.strategy,
        attempts=1,
        raw_ref=ref,
        started_at=captured_at,
        finished_at=captured_at,
    )
    with transaction.atomic():
        job = SyncJob.objects.create(
            route=route,
            travel_date=request.travel_date,
            trigger=SyncTrigger.IMPORT,
            priority=TRIGGER_PRIORITY[SyncTrigger.IMPORT],
            status=SyncJobStatus.DONE,
            started_at=captured_at,
            finished_at=captured_at,
        )
        task = SyncTask.objects.create(
            job=job,
            source=source,
            route=route,
            travel_date=request.travel_date,
            status=SyncTaskStatus.RUNNING,
            started_at=captured_at,
        )
        ingest_result(task, result)
    return "imported" if status == ResultStatus.OK else "empty day"


def import_paths(paths: list[Path], raw_dir: Path) -> Counter:
    files = raw_files(paths)
    # oldest first, so the newest answer for a route and date ends up as the current one
    files.sort(key=lambda p: p.name.rsplit("_", 1)[-1])
    return Counter(import_file(path, raw_dir) for path in files)
