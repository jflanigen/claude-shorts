import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

FIXTURES = Path(os.environ.get("ROAD2K_FIXTURES", "/Users/jfl/Scratch/road2k-fixtures"))


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: fixture-based tests that decode real video")


@pytest.fixture(scope="session")
def fixtures_dir():
    return FIXTURES
