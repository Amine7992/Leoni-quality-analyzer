# LEONI QUALITY ANALYZER

Application Python locale qui automatise l'analyse des rapports Excel exportés
par **LEPS** (logiciel de production LEONI), pour construire une vision
globale de la qualité et un **historique des produits REWORK** (reprises /
non-conformités).

Projet de stage d'été — usine LEONI, ligne MBC / PFX / MPB.

## Point clé : identification des fichiers

Les fichiers Excel exportés depuis LEPS n'ont **aucun nom fixe ou
prévisible**. Le système ne regarde JAMAIS le nom d'un fichier : chaque
fichier `.xlsx` déposé dans `input_reports/` est identifié **uniquement par
l'ensemble de ses colonnes** (`excel/file_identifier.py`), lues à partir de la
ligne 2 (la ligne 1 contient un titre libre "Rework Statistics - WebReports").

Trois types de fichiers sont reconnus, tous liés aux évènements REWORK
(câblages **KO**, défectueux) :

| Type | Contenu | Signature de colonnes |
|---|---|---|
| `CAUSES` | Cause du rework, saisie au poste REW | `ErrorCode`, `ErrorText` |
| `QM_VALIDATION` | Contrôle qualité + destination de routage | `QMUserName`, `Route_Dest`, `RouteStep_Dest` |
| `PRODUCTION_LOG` | Volumétrie toutes machines/lignes (dont MPB) | `DispositionCode`, `StartedQuantity`, `CompletedQuantity` |

## Piège métier résolu : deux colonnes "Machine" distinctes

`PRODUCTION_LOG.Machine` (poste de production où le défaut est détecté, ex.
`LAD19_ETE_01`) et `CAUSES/QM.Machine` (poste REW dédié où la cause est
diagnostiquée, ex. `MBC_REW_01`) **ne représentent pas le même poste** pour un
même évènement. Le moteur de fusion (`merge/data_merger.py`) ne les confond
jamais : elles deviennent respectivement `machine_production` et
`machine_rew` dans le schéma unifié, et ne sont **jamais** utilisées comme clé
de jointure entre elles.

Stratégie de fusion (cf. docstring de `merge/data_merger.py` pour le détail) :
1. `CAUSES` + `QM_VALIDATION` → fusionnées sur `OrderNumber+SubOrderIndex+Machine`
   (rapprochement temporel étroit, tolérance 15s).
2. Résultat rattaché à `PRODUCTION_LOG` sur `OrderNumber+SubOrderIndex`
   **uniquement** (jamais `Machine`), rapprochement temporel large (tolérance
   de plusieurs jours).
3. Aucune ligne n'est jamais perdue silencieusement (lignes orphelines /
   sans date exploitable réintégrées telles quelles, comptabilisées dans
   `MergeStats`).

## Périmètre assumé : uniquement les câblages défectueux (KO)

Les fichiers de câblages **OK** (non défectueux) sont volontairement
**exclus du dataset/projet** : ils sont beaucoup trop volumineux pour être
intégrés et ne sont pas nécessaires à l'objectif (historique et analyse des
REWORK). Le système ne dépend d'aucun fichier "produits OK" et n'en traite
aucun.

Conséquence assumée, pas une limitation temporaire : il n'existe **aucune**
notion d'équilibrage OK/KO ni de comptage des cas OK dans le code. Il n'y a
donc pas de "taux de rework global" (rework / production totale) ni de "taux
de qualité par ligne" — ces métriques nécessiteraient un volume de
production OK que le projet ne cherche pas à obtenir. Chargement des
données, fusion, historique, KPI, statistiques et rapports sont conçus dès
le départ pour fonctionner uniquement à partir des évènements REWORK (KO)
disponibles dans `CAUSES`, `QM_VALIDATION` et `PRODUCTION_LOG`.

## Installation

```bash
pip install -r requirements.txt
```

Optionnel : [Ollama](https://ollama.com) en local (`ollama run llama3.2`) pour
la section "AI Insights" des rapports. Si Ollama n'est pas démarré, le
pipeline continue normalement et le rapport indique "Analyse IA non
disponible".

## Utilisation

```bash
# Traite une fois tous les .xlsx présents dans input_reports/
python main.py manual

# Avec comparaison à une période de référence (pour la détection d'anomalies)
python main.py manual --compare-start 01-06-2026 --compare-end 20-06-2026

# Surveillance continue de input_reports/ (Ctrl+C pour arrêter)
python main.py auto
```

En mode `auto`, tout `.xlsx` déposé dans `input_reports/` (peu importe son
nom) est détecté, sa stabilité est vérifiée (`FILE_STABILITY_DELAY_SECONDS`),
puis il rejoint un lot dont le traitement se déclenche
`BATCH_READY_DELAY_SECONDS` après le dernier fichier reçu.

En mode `auto` uniquement, chaque nouveau lot traité est **automatiquement
comparé au dernier lot déjà intégré à l'historique** (`history.rework_history
.last_batch`, basé sur `import_date` : la date d'intégration de chaque
fichier, pas la date des évènements eux-mêmes) - c'est ce qui alimente la
détection d'anomalies (`anomaly/anomaly_detector.py`) sans action manuelle.
Le premier lot jamais traité n'a évidemment rien à comparer (note explicite
dans "Données manquantes"). Le mode `manual` reste, lui, sur une comparaison
strictement optionnelle et explicite (`--compare-start`/`--compare-end`) :
c'est toujours à l'appelant de désigner la période de référence, jamais une
supposition automatique du "fichier le plus récent".

Les rapports (Excel multi-onglets + PDF) sont générés dans
`generated_reports/`, les graphiques dans `charts/`, et les fichiers sources
sont archivés dans `archive_store/<date>/` après traitement. L'historique
persistant des évènements REWORK vit dans `data/rework_history.parquet`
(repli CSV automatique si `pyarrow` est indisponible).

## Tests

```bash
pytest
```

42 tests couvrent : l'identification par colonnes (y compris cas ambigu et
inconnu), le nettoyage des données (dates, suppression des lignes sans
numéro de série, provenance), la stratégie de fusion (aucune perte de ligne,
non-confusion des deux colonnes Machine, modes dégradés à 1 ou 2 sources sur
3), la persistance de l'historique (typage datetime préservé y compris après
concaténation avec un historique vide), les KPI calculés uniquement à partir
des évènements REWORK (KO) disponibles, la comparaison automatique du mode
`auto` avec le dernier lot traité (et son absence au tout premier lot), et
un pipeline de bout en bout avec de vrais fichiers `.xlsx` sur disque
portant des noms de fichiers arbitraires.

Le service Ollama est simulé indisponible dans les tests (déterminisme,
vitesse, indépendance vis-à-vis de la machine d'exécution) ; le comportement
"pipeline continue sans IA" est ainsi systématiquement exercé.

Aucun fichier d'exemple réel n'étant présent dans le dépôt, les tests
utilisent des DataFrames synthétiques (`tests/conftest.py`) reproduisant
fidèlement les structures de colonnes réelles observées entre le 22 et le
27 juin 2026.

## Architecture

```
config/config.py       Toute la configuration centralisée (rien en dur ailleurs)
utils/logger.py         Logging centralisé (fichier + console)
models/                 Dataclasses (ExcelFile, AnalysisBatch, AIInsight) + schéma REWORK unifié
excel/                  Identification par colonnes, lecture, validation, nettoyage
batch/                  Constitution des lots, dédoublonnage par checksum SHA-256
merge/                  Fusion CAUSES + QM_VALIDATION + PRODUCTION_LOG -> table unifiée
history/                Historique persistant (Parquet/CSV), déduplication, filtrage par période
analysis/                KPI, rework, machine, ligne, opératrice, série, cause
comparison/             Comparaison entre deux ensembles explicitement fournis
anomaly/                Détection d'anomalies (formulation non-accusatoire)
visualization/          Graphiques (pie, barres, évolution, Pareto, comparaison)
ai/                      Intégration Ollama (résumé JSON -> texte, jamais l'inverse)
reports/                Rapports Excel multi-onglets + PDF complet
archive/                Archivage des fichiers traités
watcher/                Surveillance de input_reports/ + regroupement en lots
main.py                  Orchestration (modes "manual" et "auto")
tests/                   Suite pytest (42 tests, DataFrames synthétiques)
```

## Ce qu'il reste à faire

- Valider les seuils d'anomalies (`ANOMALY_REWORK_RATE_INCREASE_THRESHOLD_PCT`,
  `ANOMALY_MIN_SAMPLE_SIZE`) avec l'expérience terrain une fois plus de
  données réelles disponibles.
- Tester le pipeline sur de vrais exports LEPS (les tests actuels utilisent
  des données synthétiques fidèles à la structure réelle, mais pas de
  volumétrie réelle comme le fichier PRODUCTION_LOG à ~3595 lignes).
