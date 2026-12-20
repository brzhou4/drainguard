"""Startup reads only precomputed files, never the network, and never shows placeholder drains."""
import socket

import pandas as pd
import pytest

from src import backtest, build_data, data, live
from tests.conftest import zone_around


@pytest.fixture
def processed(tmp_path, monkeypatch, city):
    monkeypatch.setattr(data, "PROCESSED", tmp_path)
    monkeypatch.setattr(live, "TEST_START", pd.Timestamp("2022-03-12"))  # the last storm in the small test city
    # K = 2 and 25 random draws: the test city has 30 drains, 3 of them in the zone
    monkeypatch.setattr(backtest, "run_all", lambda r, i, z: pd.concat(
        [backtest.run_storm(r, i, "2022-03-12", ks=(2,), draws=25, in_zone=z).assign(k=25)]))
    build_data.write_outputs(*city, zone_around([1]), downloaded="2026-12-20", out_dir=tmp_path)
    return tmp_path


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network used while loading the page")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def test_load_all_reads_precomputed_files_without_network(processed, no_network, city):
    ranked, inlets = data.load_all()
    assert len(inlets) == len(city[1])
    assert list(ranked["rank"]) == sorted(ranked["rank"])
    assert not ranked["is_fake"].any()


def test_build_writes_every_output_and_stamp(processed):
    for name in build_data.OUTPUTS:
        assert (processed / name).exists(), name
    assert data.load_results()["data_last_updated"] == "2026-12-20"
    assert data.last_updated_text() == "Data last updated: December 20, 2026"
    assert len(data.flood_cells())


@pytest.mark.parametrize("name", ["drain_scores.csv", "all_drains.csv", "results.json"])
def test_missing_file_raises_instead_of_placeholder(processed, name):
    (processed / name).unlink()
    with pytest.raises(data.DataNotAvailable):
        data.load_all()


@pytest.mark.parametrize("column,value", [("is_fake", True), ("asset_id", "FAKE-1001")])
def test_fake_rows_are_refused(processed, column, value):
    d = pd.read_csv(processed / "drain_scores.csv").astype({"asset_id": object})
    d.loc[0, column] = value
    d.to_csv(processed / "drain_scores.csv", index=False)
    with pytest.raises(data.DataNotAvailable):
        data.load_all()


def test_failed_refresh_keeps_the_old_files(processed, monkeypatch):
    before = {p.name: p.read_bytes() for p in processed.iterdir()}
    monkeypatch.setattr(build_data, "download", lambda: (_ for _ in ()).throw(OSError("offline")))
    with pytest.raises(OSError):
        build_data.build(out_dir=processed)
    assert {p.name: p.read_bytes() for p in processed.iterdir()} == before


def test_committed_files_are_real():
    ranked, inlets = data.load_all()
    assert len(ranked) == 250 and len(inlets) > 20_000
    assert not ranked["asset_id"].str.startswith("FAKE").any()


def test_neighborhoods_come_from_the_committed_file(no_network):
    assert len(data.neighborhoods_geojson()["features"]) == 41
