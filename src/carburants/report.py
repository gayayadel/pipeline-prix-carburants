"""Figures d'analyse construites uniquement à partir des tables *marts*."""

from __future__ import annotations

import json
import os
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.environ.get("DUCKDB_PATH", ROOT / "data" / "warehouse.duckdb"))
FIGURES_DIR = ROOT / "reports" / "figures"

plt.rcParams.update({"figure.dpi": 120, "axes.spines.top": False, "axes.spines.right": False})
COLORS = {"Gazole": "#1f4e79", "E10": "#2e8b57", "SP98": "#e67e22"}
JOURS = ["Dim", "Lun", "Mar", "Mer", "Jeu", "Ven", "Sam"]


def plot_prix_national(con) -> None:
    df = con.execute(
        "select * from marts.mart_prix_national_jour "
        "where carburant in ('Gazole', 'E10', 'SP98') order by jour"
    ).df()
    fig, ax = plt.subplots(figsize=(10, 4.5))
    for carb, g in df.groupby("carburant"):
        ax.plot(g["jour"], g["prix_median"], color=COLORS[carb], lw=1.8, label=carb)
        ax.fill_between(g["jour"], g["prix_p10"], g["prix_p90"], color=COLORS[carb], alpha=0.12)
    ax.set_ylabel("€ / litre")
    ax.set_title("Prix médian des carburants en France (bande : 10e-90e centile des stations)")
    ax.legend(frameon=False, loc="upper left")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "prix_national.png")
    plt.close(fig)


def plot_ruptures(con) -> None:
    df = con.execute(
        "select * from marts.mart_ruptures_jour "
        "where carburant in ('Gazole', 'E10', 'SP98') order by jour"
    ).df()
    fig, ax = plt.subplots(figsize=(10, 3.8))
    for carb, g in df.groupby("carburant"):
        smooth = g.set_index("jour")["pct_en_rupture"].rolling(7, min_periods=1).mean()
        ax.plot(smooth.index, smooth.values, color=COLORS[carb], lw=1.6, label=carb)
    ax.set_ylabel("% des stations")
    ax.set_title("Stations en rupture de stock (moyenne glissante 7 jours)")
    ax.legend(frameon=False, loc="upper left")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "ruptures.png")
    plt.close(fig)


def plot_rythme(con) -> None:
    df = con.execute("select * from marts.mart_rythme_changements").df()
    grid = np.zeros((7, 24))
    for row in df.itertuples():
        grid[int(row.jour_semaine), int(row.heure)] = row.nb_changements
    order = [1, 2, 3, 4, 5, 6, 0]  # lundi en premier
    grid = grid[order] / grid.sum() * 100
    fig, ax = plt.subplots(figsize=(10, 3.4))
    im = ax.imshow(grid, aspect="auto", cmap="Blues")
    ax.set_yticks(range(7), [JOURS[i] for i in order])
    ax.set_xticks(range(0, 24, 2))
    ax.set_xlabel("Heure de la mise à jour")
    ax.set_title("Quand les stations changent-elles leurs prix ? (% des changements)")
    fig.colorbar(im, ax=ax, fraction=0.025)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "rythme_changements.png")
    plt.close(fig)


def plot_carte(con) -> None:
    df = con.execute(
        """
        select s.longitude, s.latitude, f.prix_litre
        from marts.fct_prix_journalier f
        join marts.dim_stations s using (station_id)
        where f.carburant = 'Gazole'
          and f.jour = (select max(jour) from marts.fct_prix_journalier)
          and s.latitude between 41 and 51.5 and s.longitude between -5.5 and 10
        """
    ).df()
    lo, hi = df["prix_litre"].quantile([0.02, 0.98])
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    sc = ax.scatter(
        df["longitude"], df["latitude"], c=df["prix_litre"].clip(lo, hi), s=2, cmap="RdYlGn_r"
    )
    ax.set_aspect(1 / np.cos(np.radians(46.5)))
    ax.axis("off")
    n = f"{len(df):,}".replace(",", " ")
    ax.set_title(f"Prix du gazole par station ({n} stations, dernier jour connu)")
    fig.colorbar(sc, ax=ax, fraction=0.035, label="€ / litre")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "carte_gazole.png")
    plt.close(fig)


def key_figures(con) -> dict:
    q = lambda sql: con.execute(sql).fetchone()  # noqa: E731
    (n_fct,) = q("select count(*) from marts.fct_prix_journalier")
    (n_stations,) = q("select count(*) from marts.dim_stations")
    (n_releves,) = q("select count(*) from staging.stg_prix")
    (n_aberrants,) = q("select count(*) from staging.stg_prix where est_aberrant")
    debut, fin = q("select min(jour), max(jour) from marts.fct_prix_journalier")
    surcout = con.execute(
        "select carburant, round(avg(surcout_litre), 3) from marts.mart_prime_autoroute "
        "where carburant in ('Gazole', 'E10', 'SP98') group by 1"
    ).fetchall()
    return {
        "periode": [str(debut), str(fin)],
        "releves_de_prix": n_releves,
        "releves_aberrants_exclus": n_aberrants,
        "stations": n_stations,
        "lignes_fct_prix_journalier": n_fct,
        "surcout_autoroute_moyen_eur_litre": dict(surcout),
    }


def make_report() -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    # Pas de read_only : dbt (dans le même processus) a déjà ouvert la base en lecture-écriture.
    con = duckdb.connect(str(DB_PATH))
    try:
        plot_prix_national(con)
        plot_ruptures(con)
        plot_rythme(con)
        plot_carte(con)
        figures = key_figures(con)
    finally:
        con.close()
    (ROOT / "reports" / "chiffres_cles.json").write_text(
        json.dumps(figures, indent=2, ensure_ascii=False)
    )


if __name__ == "__main__":
    make_report()
