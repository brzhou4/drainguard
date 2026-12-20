"""Run the real pages with Streamlit's test harness, with the network blocked."""
import socket
import time
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src import data, store, weather

ROOT = Path(__file__).resolve().parents[1]
PAGES = ["views/command_center.py", "views/volunteer.py", "views/evidence.py", "views/flood_calculator.py"]
DATA_PAGES = PAGES[:3]
MARKER = dict(zip(PAGES, ["Drains to check", "Check a drain near you", "Does it work?", "Flood Calculator"]))  # proves the page opened


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise OSError("network blocked in tests")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(store, "PROCESSED", tmp_path)  # volunteer data never touches the repo
    weather.reset()


def open_page(page):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    at.run()
    if page != PAGES[0]:
        at.switch_page(page).run()
    return at


def text_of(at):
    parts = [getattr(e, "value", "") for kind in ("markdown", "caption", "title", "subheader", "warning", "error", "info")
             for e in getattr(at, kind)]
    return "\n".join(str(p) for p in parts)


@pytest.mark.parametrize("page", PAGES)
def test_page_runs_offline_with_the_data_stamp(page):
    at = open_page(page)
    assert not at.exception
    assert data.last_updated_text() in text_of(at)
    assert MARKER[page] in text_of(at)
    assert "FAKE" not in text_of(at)


@pytest.mark.parametrize("page", DATA_PAGES)
def test_missing_data_shows_a_clear_error(page, monkeypatch, tmp_path):
    monkeypatch.setattr(data, "PROCESSED", tmp_path / "empty")
    at = open_page(page)
    assert not at.exception
    assert any("Data not available" in e.value for e in at.error)
    assert not at.dataframe


def test_slow_forecast_does_not_block_the_page(monkeypatch):
    monkeypatch.setattr(weather, "get_forecast", lambda: time.sleep(5) or [])
    t = time.time()
    storm = weather.current_storm()
    assert time.time() - t < 1
    assert storm["level"] == "loading"


def test_both_metrics_and_their_meaning_are_on_command_center_and_evidence():
    r = data.load_results()
    for page in (PAGES[0], PAGES[2]):
        text = text_of(open_page(page)).lower()
        for part in ("hit rate", "coverage", "random", f"{r['hit_rate']:.0%}", f"{r['coverage']:.0%}",
                     f"{r['random_hit_rate']:.0%}", f"{r['random_coverage']:.0%}", "share of"):
            assert part in text, (page, part)


def test_evidence_shows_every_storm_the_average_and_the_worst():
    at = open_page(PAGES[2])
    shown = at.dataframe[0].value
    assert len(shown) == 8  # 7 storms + average
    assert "Average" in str(shown.iloc[-1].iloc[0])
    assert "Worst storm" in text_of(at) and "Dec 11, 2014" in text_of(at)


def test_evidence_compares_with_the_city_flood_zone():
    at = open_page(PAGES[2])
    assert any("City flood zone" in c for c in at.dataframe[0].value.columns)
    assert "100-Year Storm Flood Risk Zone" in text_of(at)

DISCLAIMER = ("DrainGuard is an independent student project using San Francisco open data. It is not affiliated with or "
              "endorsed by the City and County of San Francisco or SFPUC. Report flooding or clogged drains to SF 311.")


@pytest.mark.parametrize("page", PAGES)
def test_every_page_says_it_is_unofficial(page):
    assert DISCLAIMER in text_of(open_page(page))


def test_the_disclaimer_shows_even_when_data_is_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(data, "PROCESSED", tmp_path / "empty")
    assert DISCLAIMER in text_of(open_page(PAGES[0]))


def test_the_forecast_box_does_not_read_like_an_official_alert():
    text = text_of(open_page(PAGES[0]))
    assert "· SAN FRANCISCO" not in text and "ALL CLEAR" not in text
    assert "not an official alert" in text


@pytest.mark.parametrize("page", PAGES[:2])
def test_demo_only_banner_depends_on_supabase(page, monkeypatch):
    monkeypatch.setattr(store, "backend", lambda: "csv")
    assert any("Demo only" in e.value for e in open_page(page).info)


def test_no_demo_banner_when_data_is_kept(monkeypatch):
    import pandas as pd
    monkeypatch.setattr(store, "backend", lambda: "supabase")
    monkeypatch.setattr(store, "read", lambda table: pd.DataFrame(columns=store.TABLES[table]))
    assert not any("Demo only" in e.value for e in open_page(PAGES[0]).info)


def walk_links(at):
    return [b for b in at.get("link_button") if "google.com/maps/dir" in b.proto.url]


def test_walking_directions_need_the_age_answer_and_keep_the_safety_rules():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    at.session_state["spot"] = (37.7625, -122.4155, "test")
    at.run()
    at.switch_page(PAGES[1]).run()
    assert "Look and report only" in text_of(at) and "during a storm" in text_of(at)
    assert not walk_links(at)
    at.radio(key="age").set_value("age_minor").run()
    assert walk_links(at)
    assert "bring your adult" in text_of(at)


def test_city_form_loads_only_when_asked():
    """The city's form scrolls the page to itself while loading, which hid the safety warning."""
    at = open_page(PAGES[1])
    assert not at.get("iframe")
    at.toggle(key="show_form").set_value(True).run()
    assert at.get("iframe")


@pytest.mark.parametrize("page", [PAGES[0], PAGES[2]])
def test_pages_say_the_live_list_is_newer_than_the_tested_one(page):
    text = text_of(open_page(page))
    assert "Today's list also learns from" in text
    assert "same picks" not in text


def test_blocked_is_recorded_as_reported_only_after_someone_confirms_it(monkeypatch):
    import streamlit as st
    from types import SimpleNamespace as NS
    real = st.dataframe
    monkeypatch.setattr(st, "dataframe", lambda *a, **k: (real(*a, **k), NS(selection=NS(rows=[0])))[1])  # first row picked
    last = lambda: store.read("drain_status")["status"].iloc[-1]
    button = lambda at, label: next(b for b in at.button if b.label == label)

    at = open_page(PAGES[0])
    assert not [b for b in at.button if b.label == "I reported it to 311"]
    button(at, "Blocked").click().run()
    assert last() == "Blocked"
    assert any("mobile311.sfgov.org" in b.proto.url for b in at.get("link_button"))
    button(at, "I reported it to 311").click().run()
    assert last() == "Blocked - reported to 311"
    assert not [b for b in at.button if b.label == "I reported it to 311"]
