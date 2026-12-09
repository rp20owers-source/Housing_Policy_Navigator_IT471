import pathlib
import sys

import duckdb
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "etl"))

WAREHOUSE = ROOT / "warehouse" / "housing_navigator.duckdb"


@pytest.fixture(scope="session")
def root() -> pathlib.Path:
    return ROOT


@pytest.fixture(scope="session")
def con():
    if not WAREHOUSE.exists():
        pytest.skip("warehouse not built - run: python run_pipeline.py")
    c = duckdb.connect(str(WAREHOUSE), read_only=True)
    yield c
    c.close()


@pytest.fixture(scope="session")
def nav(con):
    from assistant import Navigator
    return Navigator(con, llm=None)
