"""Extraction : archives XML du gouvernement -> Parquet (couche *bronze*).

Les fichiers annuels font ~400 Mo de XML décompressé. On les lit en **streaming**
(``iterparse`` + libération de chaque élément traité) pour garder une empreinte mémoire
constante, et on écrit le résultat par lots dans des fichiers Parquet.

Le format source est décrit sur https://www.prix-carburants.gouv.fr/rubrique/opendata/ :
un élément ``<pdv>`` par point de vente, contenant ses ``<prix>``, ``<rupture>`` (ruptures
de stock) et ``<services>``.
"""

from __future__ import annotations

import argparse
import logging
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO
from xml.etree.ElementTree import iterparse

import pyarrow as pa
import pyarrow.parquet as pq
import requests

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
BRONZE_DIR = ROOT / "data" / "bronze"
URL_ANNUEL = "https://donnees.roulez-eco.fr/opendata/annee/{year}"

STATION_SCHEMA = pa.schema(
    [
        ("station_id", pa.int64()),
        ("latitude", pa.float64()),
        ("longitude", pa.float64()),
        ("code_postal", pa.string()),
        ("type_route", pa.string()),
        ("adresse", pa.string()),
        ("ville", pa.string()),
        ("services", pa.list_(pa.string())),
        ("automate_24_24", pa.bool_()),
        ("fichier_source", pa.string()),
    ]
)
PRIX_SCHEMA = pa.schema(
    [
        ("station_id", pa.int64()),
        ("carburant", pa.string()),
        ("maj", pa.string()),
        ("valeur", pa.float64()),
        ("fichier_source", pa.string()),
    ]
)
RUPTURE_SCHEMA = pa.schema(
    [
        ("station_id", pa.int64()),
        ("carburant", pa.string()),
        ("debut", pa.string()),
        ("fin", pa.string()),
        ("fichier_source", pa.string()),
    ]
)


@dataclass
class Batch:
    stations: list[dict] = field(default_factory=list)
    prix: list[dict] = field(default_factory=list)
    ruptures: list[dict] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.prix)


def _coord(value: str | None) -> float | None:
    """Les coordonnées sont en degrés x 100 000 (``4620100`` -> ``46.201``)."""
    if not value:
        return None
    try:
        return float(value) / 100_000
    except ValueError:
        return None


def _price(value: str | None) -> float | None:
    """Prix en €/L. Les anciens fichiers l'exprimaient en millièmes d'euro (``1707``)."""
    if not value:
        return None
    v = float(value)
    return v / 1000 if v > 100 else v


def parse_pdv_stream(stream: IO[bytes], source: str, batch_size: int = 200_000) -> Iterator[Batch]:
    """Parcourt le XML et produit des lots de lignes, sans charger le fichier en mémoire."""
    batch = Batch()
    for _, elem in iterparse(stream, events=("end",)):
        if elem.tag != "pdv":
            continue
        sid = int(elem.get("id"))
        horaires = elem.find("horaires")
        batch.stations.append(
            {
                "station_id": sid,
                "latitude": _coord(elem.get("latitude")),
                "longitude": _coord(elem.get("longitude")),
                "code_postal": elem.get("cp"),
                "type_route": elem.get("pop"),
                "adresse": (elem.findtext("adresse") or "").strip() or None,
                "ville": (elem.findtext("ville") or "").strip() or None,
                "services": [s.text for s in elem.iterfind("services/service") if s.text],
                "automate_24_24": horaires is not None and horaires.get("automate-24-24") == "1",
                "fichier_source": source,
            }
        )
        for p in elem.iterfind("prix"):
            batch.prix.append(
                {
                    "station_id": sid,
                    "carburant": p.get("nom"),
                    "maj": p.get("maj"),
                    "valeur": _price(p.get("valeur")),
                    "fichier_source": source,
                }
            )
        for r in elem.iterfind("rupture"):
            batch.ruptures.append(
                {
                    "station_id": sid,
                    "carburant": r.get("nom"),
                    "debut": r.get("debut") or None,
                    "fin": r.get("fin") or None,
                    "fichier_source": source,
                }
            )
        elem.clear()  # libère la mémoire du sous-arbre traité
        if len(batch) >= batch_size:
            yield batch
            batch = Batch()
    if batch.stations:
        yield batch


def xml_to_parquet(stream: IO[bytes], source: str, out_dir: Path = BRONZE_DIR) -> dict[str, int]:
    """Écrit ``stations``, ``prix`` et ``ruptures`` dans ``out_dir/<table>/<source>.parquet``."""
    tables = {"stations": STATION_SCHEMA, "prix": PRIX_SCHEMA, "ruptures": RUPTURE_SCHEMA}
    writers, counts = {}, dict.fromkeys(tables, 0)
    tmp_paths = {}
    try:
        for batch in parse_pdv_stream(stream, source):
            for name, schema in tables.items():
                rows = getattr(batch, name)
                if not rows:
                    continue
                if name not in writers:
                    (out_dir / name).mkdir(parents=True, exist_ok=True)
                    tmp_paths[name] = out_dir / name / f"{source}.parquet.part"
                    writers[name] = pq.ParquetWriter(tmp_paths[name], schema, compression="zstd")
                writers[name].write_table(pa.Table.from_pylist(rows, schema=schema))
                counts[name] += len(rows)
    finally:
        for w in writers.values():
            w.close()
    # Écriture atomique : un fichier final n'existe que si l'extraction est allée au bout.
    for tmp in tmp_paths.values():
        tmp.replace(tmp.with_suffix(""))
    return counts


def download(year: int, dest: Path = RAW_DIR, force: bool = False) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / f"PrixCarburants_annuel_{year}.zip"
    if path.exists() and not force:
        return path
    log.info("téléchargement %d", year)
    with requests.get(URL_ANNUEL.format(year=year), stream=True, timeout=300) as resp:
        resp.raise_for_status()
        tmp = path.with_suffix(".part")
        with tmp.open("wb") as fh:
            for chunk in resp.iter_content(1 << 20):
                fh.write(chunk)
        tmp.replace(path)
    return path


def extract_zip(path: Path, out_dir: Path = BRONZE_DIR, force: bool = False) -> None:
    source = path.stem
    if (out_dir / "prix" / f"{source}.parquet").exists() and not force:
        log.info("déjà extrait : %s", source)
        return
    with zipfile.ZipFile(path) as zf:
        (member,) = [m for m in zf.namelist() if m.endswith(".xml")]
        with zf.open(member) as stream:
            counts = xml_to_parquet(stream, source, out_dir)
    log.info("%s : %s", source, counts)


def main() -> None:
    parser = argparse.ArgumentParser(description="Télécharge et extrait les prix des carburants.")
    parser.add_argument("--years", type=int, nargs="+", default=[2024, 2025, 2026])
    parser.add_argument("--force", action="store_true", help="re-télécharge et ré-extrait")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for year in args.years:
        extract_zip(download(year, force=args.force), force=args.force)


if __name__ == "__main__":
    main()
