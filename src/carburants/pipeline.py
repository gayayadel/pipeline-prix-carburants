"""Orchestration de bout en bout : extraction -> dbt build (modèles + tests) -> rapport.

    python -m carburants.pipeline                 # 2024 -> 2026, tout le pipeline
    python -m carburants.pipeline --years 2025    # une seule année
    python -m carburants.pipeline --skip-extract  # ne relance que dbt et le rapport

Chaque étape est idempotente : relancer le pipeline ne re-télécharge ni ne ré-extrait
les fichiers déjà traités, et dbt reconstruit les tables à partir de la couche bronze.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from carburants import extract

log = logging.getLogger("pipeline")
ROOT = Path(__file__).resolve().parents[2]
DBT_DIR = ROOT / "dbt"


@contextmanager
def step(name: str):
    start = time.perf_counter()
    log.info("▶ %s", name)
    yield
    log.info("✔ %s (%.1f s)", name, time.perf_counter() - start)


def run_dbt(args: list[str]) -> None:
    from dbt.cli.main import dbtRunner

    # Chemins absolus : les vues de staging les conservent, elles restent donc lisibles
    # quel que soit le répertoire courant de l'outil qui les interroge ensuite.
    os.environ.setdefault("BRONZE_DIR", extract.BRONZE_DIR.as_posix())
    os.environ.setdefault("DUCKDB_PATH", (ROOT / "data" / "warehouse.duckdb").as_posix())
    cwd = os.getcwd()
    os.chdir(DBT_DIR)
    try:
        result = dbtRunner().invoke([*args, "--profiles-dir", "."])
    finally:
        os.chdir(cwd)
    if not result.success:
        # Un test dbt en échec arrête le pipeline : on ne publie pas de données douteuses.
        log.error("dbt a échoué, rapport non généré")
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeline prix des carburants.")
    parser.add_argument("--years", type=int, nargs="+", default=[2024, 2025, 2026])
    parser.add_argument("--skip-extract", action="store_true")
    parser.add_argument("--skip-report", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if not args.skip_extract:
        with step("extraction XML -> Parquet"):
            for year in args.years:
                extract.extract_zip(extract.download(year))

    with step("dbt build (seeds, modèles, tests)"):
        run_dbt(["build"])

    if not args.skip_report:
        from carburants.report import make_report

        with step("rapport"):
            make_report()


if __name__ == "__main__":
    main()
