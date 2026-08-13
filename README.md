# North American Well Data

I'm working on collecting open source well data using Python. The idea behind the project is collecting and
organizing public North American oil and gas well data to potentially use for modelling and market analysis in the future.

## Current Objective: Alberta data collection

I am starting off trying to collect and clean Alberta Energy Regulator (AER)
bulk datasets such as:

| Source ID | Purpose |
|---|---|
| `aer_well_licence_inventory` | Master inventory of Alberta well licences |
| `aer_well_casing_failures` | Reported casing-failure events |
| `aer_vent_flow_gas_migration` | Reported surface casing vent-flow and gas-migration events |

I may eventually try a General Well Data Tableau connector and have some code written for it
but is parked for now and is not used by the workflow below.

## Repository structure

```text
north-american-well-data/
├── config/
│   └── sources.yaml
├── data/
│   ├── raw/          # exact regulator downloads
│   ├── processed/    # minimally cleaned source snapshots
│   └── curated/      # research-ready Alberta tables
├── docs/
│   ├── architecture.md
│   └── alberta-curation.md
├── notebooks/
├── src/na_well_data/
│   ├── alberta.py
│   ├── cli.py
│   ├── downloader.py
│   ├── processing.py
│   ├── registry.py
│   └── settings.py
├── tests/
├── DATA_SOURCES.md
└── pyproject.toml
```

## 1. Set up Python

From the repository folder, create the virtual environment:

```powershell
py -m venv .venv
```

If PowerShell allows script activation:

```powershell
.\.venv\Scripts\Activate.ps1
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.venv\Scripts\Activate.ps1
```

Or use the virtual-environment Python directly without activation.

Install the project:

```powershell
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## 2. Check the project

```powershell
pytest
well-data sources
```

## 3. Download the three Alberta datasets

```powershell
well-data download aer_well_licence_inventory
well-data download aer_well_casing_failures
well-data download aer_vent_flow_gas_migration
```

Or

```powershell
well-data download all
```

Each run creates an immutable timestamped snapshot under `data/raw/` with a JSON
manifest and SHA-256 checksum.

## 4. Build the minimally processed layer

```powershell
well-data process all
```

The resulting `latest.csv` files retain source values as strings and add
provenance fields. This protects values such as well licence numbers from losing
leading zeros.

## 5. Build the Alberta curated layer

```powershell
well-data curate-alberta
```

This creates:

```text
data/curated/alberta/
├── wells.csv
├── casing_failure_events.csv
├── vent_flow_gas_migration_events.csv
├── well_integrity_summary.csv
└── join_quality.json
```

### `wells.csv`

One row per row in the AER well licence inventory, with typed latitude,
longitude, status date, and a standardized licence number.

### `casing_failure_events.csv`

One row per reported casing failure. A single well may have multiple rows.

### `vent_flow_gas_migration_events.csv`

One row per reported surface casing vent-flow or gas-migration event. A single
well may have multiple rows.

### `well_integrity_summary.csv`

One row per inventory well with simple counts and first/latest dates for the two
integrity-event families. This is convenient for exploration but does not
replace the event tables.

### `join_quality.json`

A small quality report showing how well event licence numbers match the master
inventory and flagging suspicious date relationships for investigation.

## The Alberta join key

The three AER files format well licence numbers differently. For example:

```text
W 0319903
 0005406
W 0075880
```

The curated layer preserves the source value in `licence_number_raw` and creates
a canonical seven-character string:

```text
licence_number = 0319903
licence_id     = W 0319903
```

Never convert `licence_number` to an integer. The leading zeros are part of the
identifier format.

## Normal workflow

Once the environment is installed, a normal refresh is only three commands:

```powershell
well-data download all
well-data process all
well-data curate-alberta
```

Then inspect:

```text
data/curated/alberta/join_quality.json
```

before beginning analysis.

## Why raw, processed, and curated are separate

The raw files are evidence of exactly what the regulator published at a point
in time. The processed layer handles generic file cleanup without changing the
meaning of source fields. The curated layer contains our research decisions,
such as how an AER licence number is standardized and how dates are interpreted.

Keeping these stages separate lets us change our cleaning logic later without
redownloading or silently rewriting the source data.

## Data and Git

Downloaded and generated regulator data are ignored by Git. Commit source code,
configuration, documentation, and small synthetic test fixtures; do not commit
the regulator datasets themselves unless their redistribution terms have been
reviewed.
