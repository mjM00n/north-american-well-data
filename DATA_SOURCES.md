# Data source notes

The MIT license in this repository applies to the code, not automatically to
third-party data downloaded by the code. Before redistributing data, review the
publisher's current terms, attribution requirements, and confidentiality rules.

## Alberta AER Well Licence Inventory

- Publisher: Alberta Energy Regulator
- Landing page: https://www.aer.ca/data-and-performance-reports/activity-and-data/licence-reports
- Expected cadence: daily
- Access: free bulk CSV
- Purpose: broad index of Alberta well licences used to identify wells for later
  enrichment

## Alberta AER General Well Data

- Publisher: Alberta Energy Regulator
- Landing page: https://www.aer.ca/data-and-performance-reports/activity-and-data/lists-and-activities/general-well-data
- Expected cadence: daily
- Access: targeted Tableau search by current UWI, historical UWI, or licence
  number
- Purpose: detailed on-demand enrichment for selected wells
- Important limitation: this is not the paid weekly General Well Data File for
  all Alberta; a Tableau dashboard CSV may expose only one worksheet

## Alberta AER Well Casing Failures

- Publisher: Alberta Energy Regulator
- Landing page: https://www.aer.ca/data-and-performance-reports/activity-and-data/lists-and-activities/general-well-data
- Expected cadence: daily
- Purpose: explicit well-integrity event records

## Alberta AER Vent Flow and Gas Migration

- Publisher: Alberta Energy Regulator
- Landing page: https://www.aer.ca/data-and-performance-reports/activity-and-data/lists-and-activities/general-well-data
- Expected cadence: daily
- Purpose: surface casing vent flow and gas migration events

## Maintenance note

Government download URLs and Tableau workbooks can change. The landing page is
the source of truth. If a download starts returning HTML, an HTTP error, or an
export unrelated to the requested identifier, verify the current link and
filter captions before changing `config/sources.yaml`.
