"""Alerts only go to a topic set in secrets, and are off without one."""
from pathlib import Path

import pytest

from src import alerts, data

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def posts(monkeypatch):
    sent = []

    class Ok:
        ok = True
    monkeypatch.setattr(alerts.requests, "post", lambda url, **k: sent.append(url) or Ok())
    return sent


def test_alerts_are_off_without_a_topic(posts, monkeypatch):
    monkeypatch.setattr(data, "setting", lambda name, default="": default)
    assert not alerts.alerts_on()
    assert alerts.send_city_alert("Storm", "Check drains") is False
    assert posts == []


def test_alerts_use_the_topic_from_secrets(posts, monkeypatch):
    monkeypatch.setattr(data, "setting", lambda name, default="": {"CITY_TOPIC": " my-topic "}.get(name, default))
    assert alerts.alerts_on()
    assert alerts.send_city_alert("Storm", "Check drains") is True
    assert posts == ["https://ntfy.sh/my-topic"]


def test_no_city_topic_name_is_written_in_the_code_or_example_settings():
    files = [ROOT / "app.py", ROOT / ".env.example", *(ROOT / "src").rglob("*.py"), *(ROOT / "views").glob("*.py")]
    assert not [f.name for f in files if "drainguard-city" in f.read_text()]
