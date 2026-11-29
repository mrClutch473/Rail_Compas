import copy
from pathlib import Path

import pytest
from django.core.management import call_command

from apps.catalog.models import City, Source
from apps.core.enums import SyncTrigger
from apps.offers.models import PriceSnapshot
from apps.sync.importer import import_paths
from apps.sync.models import SyncJob
from scraper.storage import load_raw_document, save_raw

pytestmark = pytest.mark.django_db

FIXTURE = Path(__file__).parent / "scraper" / "fixtures" / "onetwotrip" / "regular.json.gz"


@pytest.fixture
def catalog():
    City.objects.create(name="Волгоград", slug="volgograd", timezone="Europe/Volgograd")
    City.objects.create(name="Москва", slug="moskva")
    Source.objects.create(
        code="onetwotrip",
        name="OneTwoTrip",
        base_url="https://www.onetwotrip.com",
        collected_on_server=False,
        max_age_hours=168,
    )
    Source.objects.create(
        code="rzd_base", name="Тариф РЖД", base_url="https://ticket.rzd.ru", is_reference=True
    )


def raw_copy(tmp_path, body=None):
    request, capture, captured_at = load_raw_document(FIXTURE)
    if body is not None:
        capture = copy.deepcopy(capture)
        capture.payloads[-1]["body"] = body
    relative = save_raw(tmp_path, request, capture, captured_at)
    return tmp_path / relative, captured_at


def test_import_keeps_collection_time_and_brings_the_rzd_fare(catalog, tmp_path):
    path, captured_at = raw_copy(tmp_path)
    assert import_paths([tmp_path], tmp_path) == {"imported": 1}

    job = SyncJob.objects.get()
    assert job.trigger == SyncTrigger.IMPORT
    task = job.tasks.get()
    assert task.raw_ref == path.relative_to(tmp_path).as_posix()
    assert task.finished_at == captured_at
    codes = set(PriceSnapshot.objects.values_list("source__code", flat=True))
    assert codes == {"onetwotrip", "rzd_base"}
    assert {s.collected_at for s in PriceSnapshot.objects.all()} == {captured_at}

    assert import_paths([tmp_path], tmp_path) == {"duplicate": 1}
    assert SyncJob.objects.count() == 1


def test_blocked_answer_is_not_imported(catalog, tmp_path):
    raw_copy(tmp_path, body={"error": "ATTEMPTS_EXCEEDED", "result": {}})
    assert import_paths([tmp_path], tmp_path) == {"blocked": 1}
    assert not SyncJob.objects.exists()


def test_command_prints_summary(catalog, tmp_path, capsys):
    raw_copy(tmp_path)
    call_command("import_raw", str(tmp_path))
    assert "imported: 1" in capsys.readouterr().out
