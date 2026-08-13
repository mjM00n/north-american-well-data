# AER General Well Data Tableau integration

## Why this source is handled differently

The Alberta Energy Regulator publishes a free General Well Data Tableau report
for searches by current UWI, historical UWI, or well licence number. The full
weekly General Well Data File for all Alberta is a separate paid product.

This repository therefore treats the Tableau report as an **on-demand enrichment
source**, not a bulk province-wide source.

## Supported command

```bash
well-data aer-general-well \
  --well-identifier "<UWI>"
```

Other supported inputs are:

```bash
--historical-well-identifier "<HISTORICAL-UWI>"
--licence-number "<LICENCE-NUMBER>"
--input path/to/requests.csv
```

The request CSV must contain:

```csv
lookup_type,lookup_value
well_identifier,<UWI>
licence_number,<LICENCE-NUMBER>
```

## How the connector works

For each lookup, the connector:

1. appends a Tableau URL filter to the official `.csv` view URL;
2. downloads the response using a descriptive user agent;
3. rejects empty files and HTML error pages;
4. stores the exact response under `responses/`;
5. parses all values as strings;
6. adds the requested lookup type and value;
7. combines the responses into one raw CSV;
8. writes a manifest with URLs, headers, row counts, checksums, and a loose
   check that the requested identifier appears in the export.

## Rate and batch safeguards

- Duplicate requests are removed.
- The default delay is two seconds.
- The default maximum is 25 requests per execution.
- A batch is written atomically; a failed request removes the incomplete batch.

These are protective defaults, not a statement of an AER rate limit.

## Tableau export limitation

Tableau's documented CSV link exports view summary data. For a dashboard, the
CSV may correspond to only one worksheet rather than every visible or hidden
worksheet. The first live test must therefore verify which fields are returned
by this AER workbook.

The current connector is a sound ingestion foundation because it preserves the
raw response and all query metadata. It does not claim that one dashboard CSV
contains every General Well Data section such as casing, cementing, geological
tops, status history, or drilling occurrences.

## Configuration

The source is configured in `config/sources.yaml`:

```yaml
download_method: tableau_csv_query
query_fields:
  well_identifier: Well Identifier
  historical_well_identifier: Historical Well Identifier
  licence_number: Well Licence Number
```

If the workbook or filter captions change, update this configuration and rerun
the offline tests before making another live request.

## Appropriate usage

Use the daily all-Alberta well-licence inventory to establish the broad well
universe. Use General Well Data lookups to enrich selected wells, such as:

- wells with a casing failure;
- wells with vent flow or gas migration;
- a matched comparison group;
- a small geographic or operator cohort.

Do not use the on-demand report to imitate the paid province-wide product.
