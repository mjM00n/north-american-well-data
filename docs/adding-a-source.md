# Adding a source

## Direct CSV source

1. Confirm that the publisher permits automated access and record any data-use
   or attribution requirements.
2. Add an entry to `config/sources.yaml` with a unique lowercase `source_id`.
3. Set `download_method: direct_csv`, or omit it because this is the default.
4. Run `well-data sources` to validate the registry.
5. Run `well-data download <source_id>`.
6. Inspect the manifest and raw file.
7. Run `well-data process <source_id>`.
8. Add a small synthetic or legally redistributable fixture and a test before
   adding source-specific cleaning logic.

## Targeted Tableau CSV source

Use `download_method: tableau_csv_query` only when the publisher exposes a
Tableau view intended for filtered self-service access. Define the allowed
query types and exact Tableau filter captions:

```yaml
download_method: tableau_csv_query
query_fields:
  well_identifier: Well Identifier
  licence_number: Well Licence Number
```

A source-specific CLI command should construct requests, set a conservative
batch cap, pause between calls, preserve every response, and document whether
a dashboard export contains one worksheet or the complete required data.

Do not use a targeted Tableau search interface to imitate a restricted or paid
bulk product.

## Future connector types

ZIP, XLSX, ArcGIS, fixed-width, and HTML-table sources should use separate
connector modules rather than making the direct CSV downloader more complex.
