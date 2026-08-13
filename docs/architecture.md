# Starter architecture

The project currently has three data layers.

1. `data/raw/` - exact downloaded bytes plus a JSON manifest;
2. `data/processed/` - minimally processed source snapshots;
3. `data/curated/` - source-specific research tables with typed fields and
   cross-source identifiers.

## Raw layer

The raw layer is immutable. Never manually edit files under `data/raw/`. If
cleaning logic changes, rerun processing from the corresponding raw file.

```text
data/raw/<source_id>/retrieved_at=<UTC timestamp>/
  <source filename>.csv
  manifest.json
```

Each manifest stores the source definition, retrieval time, resolved URL,
selected response headers, byte count, and SHA-256 checksum.

## Processed layer

```text
data/processed/<source_id>/
  processed_at=<UTC timestamp>.csv
  latest.csv
  latest.summary.json
```

This layer intentionally performs only conservative transformations:

- normalizes column names to lowercase snake case;
- makes duplicate column names unique;
- adds source and raw-file provenance;
- reads source values as strings to preserve identifiers and leading zeros;
- leaves source values otherwise unchanged.

## Curated Alberta layer

```text
data/curated/alberta/
  wells.csv
  casing_failure_events.csv
  vent_flow_gas_migration_events.csv
  well_integrity_summary.csv
  join_quality.json
```

This layer contains the first source-specific transformations. It standardizes
AER well licence numbers, parses dates and numeric fields, preserves raw values,
and keeps wells separate from integrity events.

See `docs/alberta-curation.md` for details.

## Parked Tableau connector

The repository still contains the experimental AER General Well Data Tableau
connector from version 0.2, but it is disabled from bulk `download all` runs and
is not part of the current Alberta workflow.
