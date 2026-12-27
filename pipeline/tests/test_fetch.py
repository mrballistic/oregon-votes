import io
import json
import zipfile
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from orvotes.errors import StageError
from orvotes.fetch import FetchConfig, UrlFile, fetch_all, load_config
from orvotes.lookups import load_yaml
from orvotes.paths import Paths
from orvotes.plans import load_plans
from orvotes.precincts import MAPS


def make_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("a.txt", "a")
    return buffer.getvalue()


ZIP = make_zip()
Handler = Callable[[httpx.Request], httpx.Response]


class Server:
    def __init__(self, handler: Handler) -> None:
        self.urls: list[str] = []
        self.sleeps: list[float] = []
        self._handler = handler

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.urls.append(str(request.url))
        return self._handler(request)

    def fetch(self, tmp_path: Path, config: FetchConfig) -> Path:
        client = httpx.Client(transport=httpx.MockTransport(self))
        fetch_all(Paths.under(tmp_path), client, self.sleeps.append, config)
        return tmp_path / "raw"


def url_config(name: str = "a.zip") -> FetchConfig:
    return FetchConfig(urls=[UrlFile(source_id="S8", url=f"https://h.test/{name}", file=name)])


def test_retry_then_exit_2(tmp_path: Path) -> None:
    server = Server(lambda _: httpx.Response(500))
    with pytest.raises(StageError, match=r"S8.*https://h\.test/a\.zip") as error:
        server.fetch(tmp_path, url_config())
    assert error.value.exit_code == 2
    assert server.sleeps == [2, 8, 32]
    assert len(server.urls) == 4


def test_recovers_after_one_failure(tmp_path: Path) -> None:
    replies = iter([httpx.Response(503), httpx.Response(200, content=ZIP)])
    server = Server(lambda _: next(replies))
    raw = server.fetch(tmp_path, url_config())
    assert (raw / "S8" / "a.zip").exists()
    assert server.sleeps == [2]


def test_second_run_downloads_nothing(tmp_path: Path) -> None:
    server = Server(lambda _: httpx.Response(200, content=ZIP))
    server.fetch(tmp_path, url_config())
    server.fetch(tmp_path, url_config())
    assert len(server.urls) == 1


def test_changed_file_is_downloaded_again(tmp_path: Path) -> None:
    server = Server(lambda _: httpx.Response(200, content=ZIP))
    raw = server.fetch(tmp_path, url_config())
    (raw / "S8" / "a.zip").write_bytes(b"damaged")
    server.fetch(tmp_path, url_config())
    assert (raw / "S8" / "a.zip").read_bytes() == ZIP


def test_error_page_instead_of_zip_is_rejected(tmp_path: Path) -> None:
    server = Server(lambda _: httpx.Response(200, text="<html>Maintenance</html>"))
    with pytest.raises(StageError) as error:
        server.fetch(tmp_path, url_config())
    assert error.value.exit_code == 2
    assert not list((tmp_path / "raw" / "S8").glob("*"))


@pytest.mark.parametrize(
    ("file", "good"),
    [("a.pdf", b"%PDF-1.6"), ("a.geojson.gz", b"\x1f\x8b"), ("a.txt", b"USPS\tGEOID")],
)
def test_each_file_must_be_its_own_type(tmp_path: Path, file: str, good: bytes) -> None:
    raw = Server(lambda _: httpx.Response(200, content=good)).fetch(tmp_path, url_config(file))
    assert (raw / "S8" / file).read_bytes() == good
    with pytest.raises(StageError, match="S8"):
        Server(lambda _: httpx.Response(200, text="<html>")).fetch(tmp_path / "2", url_config(file))


def test_shipped_config_is_valid() -> None:
    config = load_config()
    by_source = {f.source_id for f in config.urls}
    assert by_source == {"S1", "S3", "S4", "S5", "S6", "S7"}
    assert {f.source_id for f in config.by_hand} == {"S2"}
    assert set(load_yaml("source_info.yaml")) == by_source | {"S2"}
    files = {(f.source_id, f.file) for f in [*config.urls, *config.by_hand]}
    assert len(files) == len(config.urls) + len(config.by_hand)
    assert {(m.source_id, m.file) for m in MAPS} <= files
    assert {(p.source, f"{p.id}.zip") for p in load_plans()} <= files


def test_a_file_downloaded_by_hand_is_recorded_and_never_requested(tmp_path: Path) -> None:
    page = "https://x.test/dataset"
    config = FetchConfig(by_hand=[UrlFile(source_id="S2", url=page, file="v.zip")])

    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError(request.url)

    client = httpx.Client(transport=httpx.MockTransport(refuse))
    paths = Paths.under(tmp_path)
    folder = paths.raw / "S2"
    folder.mkdir(parents=True)
    with pytest.raises(StageError, match=r"https://x.test/dataset.*S2/v.zip"):
        fetch_all(paths, client, config=config)
    (folder / "v.zip").write_bytes(b"<html>")
    with pytest.raises(StageError, match="is not a zip file"):
        fetch_all(paths, client, config=config)
    (folder / "v.zip").write_bytes(ZIP)
    fetch_all(paths, client, config=config)
    manifest = json.loads((paths.raw / "_manifest.json").read_text())
    assert manifest["S2/v.zip"]["url"] == page


def test_one_source_can_be_fetched_alone(tmp_path: Path) -> None:
    server = Server(lambda _: httpx.Response(200, content=ZIP))
    config = FetchConfig(
        urls=[UrlFile(source_id=s, url=f"https://h.test/{s}", file="a.zip") for s in ("S4", "S5")],
        by_hand=[UrlFile(source_id="S2", url="https://x.test", file="v.zip")],
    )
    client = httpx.Client(transport=httpx.MockTransport(server))
    fetch_all(Paths.under(tmp_path), client, config=config, only="S5")
    assert server.urls == ["https://h.test/S5"]
