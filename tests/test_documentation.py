"""Tests enforcing SUBMISSION.md structure/word-limit and README.md accuracy."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _check_submission_text(text: str) -> None:
    words = text.split()
    assert len(words) <= 800, f"SUBMISSION.md has {len(words)} words (limit is 800)"

    required_headers = [
        "Submission Header:",
        "Candidate Name:",
        "Institution & Roll Identifier:",
        "GitHub Repository Link:",
        "Target Commit Hash:",
    ]
    for hdr in required_headers:
        match = re.search(rf"^{re.escape(hdr)}\s+(.+)$", text, flags=re.MULTILINE)
        assert match is not None and match.group(1).strip(), f"Missing or empty header: {hdr}"

    expected_sections = [
        "## 1. Problem Definition",
        "## 2. Solution Approach with Usecase",
        "## 3. User Interface Design",
        "## 4. System Architecture & Technical Approach",
        "## 5. Invariants, Concurrency & Edge Conditions",
        "## 6. Empirical Benchmarks & Performance Metrics",
        "## 7. Trade-Off Analysis & Scalability Limits",
        "## 8. AI Assistance Audit Log (Mandatory)",
    ]
    positions = [text.find(sec) for sec in expected_sections]
    for sec, pos in zip(expected_sections, positions):
        assert pos != -1, f"Missing section: {sec}"
    assert positions == sorted(positions), "Sections in SUBMISSION.md are out of order"


def test_submission_md_structure_and_word_limit() -> None:
    """Verify SUBMISSION.md matches organisers' header, 8 ordered sections, and <= 800 words."""
    text = (ROOT / "SUBMISSION.md").read_text(encoding="utf-8")
    _check_submission_text(text)


def test_submission_md_also_passes_with_filled_metadata() -> None:
    """Verify SUBMISSION.md still passes <= 800 words when placeholders are replaced."""
    text = (ROOT / "SUBMISSION.md").read_text(encoding="utf-8")
    filled = (
        text.replace("[Full Name]", "Aryaman Sharma")
        .replace("[College Name | Roll Number]", "Example Institute of Technology | CS21B001")
        .replace("[Exact 7-to-40 character SHA]", "dff0bdcb35cc359ace5e3dde5f354b8d228a8ec3")
        .replace("[EXACT MODEL NAME(S) SHOWN IN ANTIGRAVITY]", "Gemini 3.1 Pro")
    )
    _check_submission_text(filled)


def test_readme_documents_commands_requirements_and_limitations() -> None:
    """Verify README.md documents core commands, requirements, UI, and limitations."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for token in (
        "Docker",
        "make",
        "make run",
        "make test",
        "make bench",
        "evaluate-csv",
        "http://localhost:8000",
        "30 minutes",
        "synthetic",
        "LIMITED_TRAINING_DATA",
        "INSUFFICIENT_CALIBRATION",
    ):
        assert token in text, f"README.md missing required token: {token}"
