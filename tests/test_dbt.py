"""Test d'intégration : extraction de la fixture puis `dbt build` complet (modèles + tests dbt)."""

import os
import shutil
from pathlib import Path

import duckdb
import pytest

from carburants.extract import xml_to_parquet

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).parent / "fixtures" / "PrixCarburants_test.xml"

dbt_main = pytest.importorskip("dbt.cli.main")


@pytest.fixture(scope="module")
def warehouse(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("pipeline")
    with FIXTURE.open("rb") as fh:
        xml_to_parquet(fh, "test", tmp / "bronze")
    db = tmp / "test.duckdb"
    project = tmp / "dbt"
    shutil.copytree(ROOT / "dbt", project, ignore=shutil.ignore_patterns("target", "logs"))
    env = {"BRONZE_DIR": (tmp / "bronze").as_posix(), "DUCKDB_PATH": db.as_posix()}
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    cwd = os.getcwd()
    try:
        os.chdir(project)
        result = dbt_main.dbtRunner().invoke(["build", "--profiles-dir", ".", "--quiet"])
    finally:
        os.chdir(cwd)
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    assert result.success, result.exception
    # Même configuration que la connexion ouverte par dbt dans ce processus.
    con = duckdb.connect(str(db))
    yield con
    con.close()


def test_aberrant_price_is_excluded(warehouse):
    prices = warehouse.execute(
        "select prix_litre from marts.fct_prix_journalier where carburant = 'SP98'"
    ).fetchall()
    assert prices and all(p < 3 for (p,) in prices)


def test_end_of_day_price(warehouse):
    # Le 03/01, deux relevés : c'est le dernier de la journée (18h) qui fait foi.
    (price,) = warehouse.execute(
        "select prix_litre from marts.fct_prix_journalier "
        "where station_id = 1000001 and carburant = 'Gazole' and jour = '2025-01-03'"
    ).fetchone()
    assert price == pytest.approx(1.719)


def test_departement_and_region(warehouse):
    row = warehouse.execute(
        "select code_departement, nom_region, type_route from marts.dim_stations "
        "where station_id = 2000001"
    ).fetchone()
    assert row == ("2A", "Corse", "autoroute")


def test_stock_out_detected(warehouse):
    (pct,) = warehouse.execute(
        "select pct_en_rupture from marts.mart_ruptures_jour "
        "where jour = '2025-01-05' and carburant = 'SP98'"
    ).fetchone()
    assert pct == 100
