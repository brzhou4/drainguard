"""What the project says about itself must match the code."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text()
EVIDENCE = (ROOT / "views/evidence.py").read_text()


def test_method_describes_greedy_coverage_not_a_model_we_do_not_have():
    for text in (README, EVIDENCE):
        assert "logistic" not in text.lower()
        assert "greedy maximum coverage" in text.lower()


def test_no_checks_are_claimed_that_the_repo_does_not_run():
    assert "read by hand" not in EVIDENCE
    assert "50 / 100 / 150" not in EVIDENCE
