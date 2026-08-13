from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from na_well_data.downloader import download_source
from na_well_data.registry import Source


class _CsvHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        payload = b"Licence Number,Status\n0001234,Active\n"
        self.send_response(200)
        self.send_header("Content-Type", "text/csv")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        return


def test_download_source_writes_raw_file_and_manifest(tmp_path: Path) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _CsvHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        source = Source(
            source_id="test_source",
            name="Test Source",
            publisher="Test Publisher",
            jurisdiction="CA-AB",
            landing_page="https://example.com",
            download_url=f"http://127.0.0.1:{server.server_port}/data.csv",
            format="csv",
            filename="sample.csv",
            enabled=True,
            expected_update_frequency="daily",
            description="Test",
            data_terms_note="Test",
        )

        manifest = download_source(source, tmp_path / "raw")
        snapshot_dir = next((tmp_path / "raw" / "test_source").iterdir())

        assert manifest["byte_count"] > 0
        assert len(manifest["sha256"]) == 64
        assert (snapshot_dir / "sample.csv").exists()
        assert (snapshot_dir / "manifest.json").exists()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
