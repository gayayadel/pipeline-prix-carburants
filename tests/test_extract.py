import io
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from carburants.extract import _coord, _price, parse_pdv_stream, xml_to_parquet

FIXTURE = Path(__file__).parent / "fixtures" / "PrixCarburants_test.xml"


@pytest.fixture
def batches():
    with FIXTURE.open("rb") as fh:
        return list(parse_pdv_stream(fh, "test"))


def test_counts(batches):
    (batch,) = batches
    assert len(batch.stations) == 3
    assert len(batch.prix) == 8
    assert len(batch.ruptures) == 1


def test_station_attributes(batches):
    s = {st["station_id"]: st for st in batches[0].stations}
    assert s[1000001]["latitude"] == pytest.approx(46.201)
    assert s[1000001]["ville"] == "SAINT-DENIS-LèS-BOURG"  # entité XML décodée
    assert s[1000001]["services"] == ["Station de gonflage", "Lavage automatique"]
    assert s[1000001]["automate_24_24"] is True
    assert s[2000001]["type_route"] == "A"
    assert s[3000001]["latitude"] is None


def test_price_units():
    assert _price("1.707") == 1.707
    assert _price("1707") == 1.707  # ancien format en millièmes
    assert _price("") is None
    assert _coord("4620100") == pytest.approx(46.201)
    assert _coord("abc") is None


def test_small_batches_cover_everything():
    with FIXTURE.open("rb") as fh:
        batches = list(parse_pdv_stream(fh, "test", batch_size=1))
    assert sum(len(b.prix) for b in batches) == 8
    assert sum(len(b.stations) for b in batches) == 3


def test_xml_to_parquet(tmp_path):
    counts = xml_to_parquet(io.BytesIO(FIXTURE.read_bytes()), "test", tmp_path)
    assert counts == {"stations": 3, "prix": 8, "ruptures": 1}
    table = pq.read_table(tmp_path / "prix" / "test.parquet")
    assert table.num_rows == 8
    assert not list(tmp_path.rglob("*.part"))  # écriture atomique terminée
