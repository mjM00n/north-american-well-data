# Alberta curated layer

Version 0.3 focuses on three free AER bulk datasets:

- Well Licence Inventory
- Well Casing Failures
- Vent Flow and Gas Migration

The command below builds the first research-ready relational layer:

```bash
well-data curate-alberta
```

It reads the latest processed files from all three sources and writes:

```text
data/curated/alberta/
  wells.csv
  casing_failure_events.csv
  vent_flow_gas_migration_events.csv
  well_integrity_summary.csv
  join_quality.json
```

## Why these are separate tables

`wells.csv` is intended to contain one row per AER well licence. The two event
files can contain multiple rows for the same licence. Keeping the tables
separate avoids accidentally duplicating well records when a well has more than
one integrity event.

`well_integrity_summary.csv` is a convenience table with event counts and first
and latest event dates. It is useful for exploration but should not replace the
underlying event tables.

## Canonical licence number

The source files format the same identifier differently. Examples include:

```text
W 0319903
 0005406
W 0075880
```

The curated layer preserves the original value as `licence_number_raw` and adds:

```text
licence_number   0319903
licence_id       W 0319903
```

`licence_number` is the canonical join key used inside the Alberta curated
layer. It is stored as a seven-character string, never as an integer.

## Dates and numeric fields

Source-specific date formats are converted to real dates. Depths, rates,
pressures, latitude, and longitude are converted to numeric types when they can
be parsed. Empty or unparseable values become missing values rather than guessed
values.

## Quality flags

Some source rows can contain dates that appear chronologically unusual. The
curated layer does not delete or "fix" those records. Instead it creates flags:

- `detection_before_final_drill`
- `resolution_before_detection`
- `resolution_before_report`

These flags are prompts for investigation, not declarations that the regulator
record is wrong. A date may have a source-specific meaning that differs from the
meaning we initially expect.

## Join-quality report

`join_quality.json` reports:

- invalid or unparseable licence numbers;
- duplicate licence numbers in the inventory;
- event rows that match the inventory;
- event rows that do not match the inventory;
- counts of the chronology quality flags.

Review this file after every curation run before using the outputs for analysis.
