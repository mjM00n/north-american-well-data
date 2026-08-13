from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlparse

import pandas as pd

from na_well_data.registry import Source
from na_well_data.tableau import (
    TableauQuery,
    build_tableau_csv_url,
    download_tableau_queries,
)


class _TableauCsvHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        query = parse_qs(urlparse(self.path).query)
        value = query.get("Well Identifier", [""])[0]
        payload = (
            "Well Identifier,Well Licence Number,Status\n"
            f"{value},0001234,Active\n"
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/csv")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        return


def _source(url: str) -> Source:
    return Source(
        source_id="aer_general_well_data",
        name="AER General Well Data",
        publisher="Alberta Energy Regulator",
        jurisdiction="CA-AB",
        landing_page="https://example.com",
        download_url=url,
        format="csv",
        filename="aer_general_well_data.csv",
        enabled=False,
        expected_update_frequency="daily",
        description="Test",
        data_terms_note="Test",
        download_method="tableau_csv_query",
        query_fields={
            "well_identifier": "Well Identifier",
            "historical_well_identifier": "Historical Well Identifier",
            "licence_number": "Well Licence Number",
        },
    )


def test_build_tableau_csv_url_adds_filter() -> None:
    source = _source("https://example.com/views/book/view.csv")
    url = build_tableau_csv_url(
        source,
        TableauQuery("well_identifier", "02/09-17-036-03W4/0"),
    )
    parsed = parse_qs(urlparse(url).query)

    assert parsed["Well Identifier"] == ["02/09-17-036-03W4/0"]
    assert parsed[":showVizHome"] == ["no"]
    assert parsed[":refresh"] == ["yes"]


def test_download_tableau_queries_combines_results(tmp_path: Path) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _TableauCsvHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        source = _source(
            f"http://127.0.0.1:{server.server_port}/views/book/view.csv"
        )
        manifest = download_tableau_queries(
            source,
            tmp_path / "raw",
            [TableauQuery("well_identifier", "02/09-17-036-03W4/0")],
            delay_seconds=0,
        )
        snapshot_dir = next((tmp_path / "raw" / source.source_id).iterdir())
        output = pd.read_csv(
            snapshot_dir / source.filename,
            dtype="string",
            keep_default_na=False,
        )

        assert manifest["query_count"] == 1
        assert manifest["row_count"] == 1
        assert output.loc[0, "requested_lookup_type"] == "well_identifier"
        assert output.loc[0, "requested_lookup_value"] == "02/09-17-036-03W4/0"
        assert output.loc[0, "Well Identifier"] == "02/09-17-036-03W4/0"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
