# Pipeline ELT : prix des carburants en France

![CI](https://github.com/gayayadel/pipeline-prix-carburants/actions/workflows/ci.yml/badge.svg)

Pipeline de données complet sur les **prix des carburants publiés par l'État** (toutes les
stations-service de France). Il transforme des archives XML brutes en un entrepôt analytique
**DuckDB** modélisé et testé avec **dbt**.

| | |
|---|---|
| Volume traité | **15,1 M** de relevés de prix, **15 106** stations, 2024 → 2026 |
| Table de faits | **33,8 M** de lignes (prix en vigueur par jour × station × carburant) |
| Qualité | **37 tests dbt** + 9 tests Python, exécutés à chaque run et dans la CI |
| Durée | ~2 min 30 sur un ordinateur portable (extraction 50 s, dbt 100 s) |

![Prix nationaux](reports/figures/prix_national.png)

## Architecture

```mermaid
flowchart LR
    A[donnees.roulez-eco.fr<br/>ZIP / XML annuels] -->|download.py<br/>idempotent| B[data/raw]
    B -->|extract.py<br/>iterparse en streaming| C[(Bronze<br/>Parquet zstd)]
    C -->|dbt sources| D[staging<br/>dédoublonnage, typage,<br/>contrôle de plausibilité]
    D --> E[intermediate<br/>intervalles de validité]
    E --> F[marts<br/>faits + dimensions + agrégats]
    S[seed : départements<br/>et régions] --> F
    F --> G[rapport.py<br/>figures + chiffres clés]
```

| Couche | Contenu | Matérialisation |
|---|---|---|
| **bronze** | `prix`, `stations`, `ruptures` : copie fidèle du XML, un fichier par archive | Parquet |
| **staging** | `stg_prix`, `stg_stations`, `stg_ruptures` : types, doublons, valeurs aberrantes marquées | vues |
| **intermediate** | `int_prix_intervalles` : chaque prix devient un intervalle `[valide_depuis, valide_jusqu_a[` | table |
| **marts** | `fct_prix_journalier`, `dim_stations`, `mart_prix_national_jour`, `mart_prix_departement_mois`, `mart_prime_autoroute`, `mart_rythme_changements`, `mart_ruptures_jour` | tables |

## Choix techniques

**Extraction en streaming.** Un fichier annuel fait ~400 Mo de XML. Il est lu avec
`iterparse` et chaque élément `<pdv>` est libéré après traitement : la mémoire reste constante
quelle que soit la taille du fichier. Les lignes sont écrites par lots de 200 000 en Parquet
(zstd), soit **50 Mo pour 15 M de prix**, contre 1,1 Go de XML.

**Écritures atomiques et idempotence.** Chaque fichier est écrit en `.part` puis renommé.
Un run interrompu ne laisse jamais de fichier à moitié écrit, et relancer le pipeline ne
retraite que ce qui manque.

**Des relevés ponctuels aux séries journalières.** La source ne publie que les *changements*
de prix. Pour connaître le prix d'une station un jour donné, `int_prix_intervalles` calcule
avec `lead()` la période de validité de chaque prix. `fct_prix_journalier` fait ensuite une
jointure par plage (*range join*) entre un calendrier et ces intervalles, que DuckDB exécute
efficacement (IEJoin). Un prix non mis à jour depuis plus de 30 jours est considéré comme
périmé (variable dbt `jours_validite_max_prix`).

**La qualité des données est testée, pas supposée.** Exemples de règles :

| Problème rencontré dans la source | Traitement | Test dbt |
|---|---|---|
| Même relevé présent dans plusieurs archives | `qualify row_number()` | `unique_combination` sur (station, carburant, horodatage) |
| Prix aberrants (0,019 €, 9,919 €/L) | marqués `est_aberrant` puis exclus (230 relevés) | `between` 0,40 - 3,00 €/L sur la table de faits |
| Anciennes valeurs en millièmes d'euro (`1707`) | conversion à l'extraction | test unitaire Python |
| Ruptures de stock anciennes répétées chaque année | dédoublonnage | `unique_combination` |
| Corse (`20xxx`) et outre-mer (`97x`) | macro `departement()` → 2A/2B, 3 chiffres | `relationships` vers `dim_stations` |
| Intervalles de prix qui se chevauchent | construction par `lead()` | test singulier `assert_intervalles_sans_chevauchement` |

Un test en échec **arrête le pipeline** avant la génération du rapport. C'est d'ailleurs
grâce à un test (`pct_en_rupture` entre 0 et 100) qu'une erreur de dénominateur a été
détectée dans `mart_ruptures_jour` pendant le développement.

**Tests d'intégration réalistes.** `tests/test_dbt.py` extrait un petit XML de référence
(cas limites : doublons, prix aberrant, ancien format, Corse, rupture) puis lance un
`dbt build` complet sur une base DuckDB temporaire et vérifie les résultats métier. La CI
GitHub Actions exécute ce test à chaque push.

## Ce que disent les données

- **Une flambée en 2026.** Le gazole médian passe de **1,67 €/L** en février 2026 à
  **2,42 €/L** le 20 septembre 2026 (+44 %), alors qu'il était resté entre 1,53 et 1,83 €/L
  pendant les deux années précédentes. Le gazole, habituellement moins cher que l'essence,
  devient le carburant le plus cher.
- **Des ruptures de stock inédites.** Jusqu'à **17 %** des stations sont en rupture de SP98
  (novembre 2026) et de gazole (avril 2026). En 2024-2025, la moyenne était inférieure à 1 %.

  ![Ruptures](reports/figures/ruptures.png)

- **L'autoroute coûte environ 16 centimes de plus par litre** (gazole, E10 et SP98, médiane
  mensuelle sur toute la période, voir `mart_prime_autoroute`).
- **Les prix changent surtout la nuit et le matin en semaine** : 18 % des changements de
  prix sont horodatés entre minuit et 1 h (probablement des envois automatisés), puis un pic
  entre 8 h et 10 h. Le vendredi concentre 21 % des changements, le dimanche 2 %.

  ![Rythme](reports/figures/rythme_changements.png)

- **Des écarts régionaux stables.** En 2025, le gazole était le moins cher en Bretagne
  (1,58 €/L de prix médian) et le plus cher en Île-de-France (1,70 €) et en Corse (1,75 €).

  <img src="reports/figures/carte_gazole.png" width="480">

Les chiffres clés sont régénérés à chaque run dans
[`reports/chiffres_cles.json`](reports/chiffres_cles.json).

## Lancer le projet

```bash
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
make install
make pipeline        # télécharge ~95 Mo, puis extraction, dbt build et rapport
make docs            # documentation dbt et lineage sur http://localhost:8080
make test
```

Sans `make` : `python -m carburants.pipeline --years 2024 2025 2026`.

L'entrepôt `data/warehouse.duckdb` peut ensuite être interrogé directement :

```sql
-- duckdb data/warehouse.duckdb
select nom_region, median(prix_median) as gazole
from marts.mart_prix_departement_mois
where carburant = 'Gazole' and mois >= '2026-01-01'
group by 1 order by 2;
```

## Structure

```
src/carburants/
├── extract.py      # téléchargement + XML -> Parquet en streaming
├── pipeline.py     # orchestration : extract -> dbt build -> rapport
└── report.py       # figures et chiffres clés (lit uniquement les marts)
dbt/
├── models/staging/       # sources + nettoyage
├── models/intermediate/  # intervalles de validité des prix
├── models/marts/         # faits, dimensions, agrégats
├── macros/               # tests génériques, macro département
├── seeds/                # référentiel départements / régions
└── tests/                # tests singuliers
tests/                    # tests unitaires + intégration dbt sur fixture XML
```

## Pistes d'évolution

- Chargement **incrémental** du flux quotidien (`/opendata/jour`) avec un modèle dbt
  `incremental` et une orchestration planifiée (Airflow, Dagster ou GitHub Actions `schedule`).
- Stockage bronze sur un object store (S3 / MinIO) et lecture directe par DuckDB (`httpfs`).
- Tableau de bord (Evidence, Superset) branché sur les marts.

## Données

[Prix des carburants en France](https://www.prix-carburants.gouv.fr/rubrique/opendata/),
ministère de l'Économie, Licence Ouverte 2.0. Référentiel géographique :
[geo.api.gouv.fr](https://geo.api.gouv.fr).
