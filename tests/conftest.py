"""Reusable paths for regression and layout tests."""
from pathlib import Path
import pytest


@pytest.fixture
def project_root():
    return Path(__file__).resolve().parents[1]


@pytest.fixture
def dummy_pdf(project_root):
    return project_root / "tests" / "test_data" / "dummy.pdf"
