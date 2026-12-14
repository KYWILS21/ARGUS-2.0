import os

import pandas as pd
import pytest

from argus_lib import data

CSV = """Date,Service,Revenue,Customer
2026-01-05,Drain Cleaning,"$1,200.00",A
2026-01-12,Water Heater,$2500,B
2026-02-03,Drain Cleaning,$800,C
2026-02-20,Inspection,$150,A
2026-03-01,Water Heater,$3000,D
"""


@pytest.fixture
def jobs(tmp_path):
    f = tmp_path / "Plumbing Jobs.csv"
    f.write_text(CSV)
    data.ingest(str(f))
    return "plumbing_jobs"


def test_ingest(jobs):
    df = data._load(jobs)
    assert list(df.columns) == ["date", "service", "revenue", "customer"]
    assert df["revenue"].sum() == 7650
    assert pd.api.types.is_datetime64_any_dtype(df["date"])
    assert data.list_datasets()[0]["name"] == jobs


def test_profile_and_query(jobs):
    assert "5 rows" in data.profile(jobs)
    out = data.query(jobs, "SELECT service, SUM(revenue) AS rev FROM data GROUP BY 1 ORDER BY 2 DESC")
    assert out.splitlines()[2].startswith("| Water Heater | 5,500.00")


@pytest.mark.parametrize("sql", [
    "DROP TABLE data", "SELECT 1; SELECT 2", "SELECT * FROM read_csv('/etc/passwd')",
    "SELECT * FROM read_text('/etc/hostname')", "COPY data TO '/tmp/x.csv'",
    "WITH x AS (SELECT 1) SELECT * FROM read_csv_auto('/etc/passwd')",
])
def test_sandbox(jobs, sql):
    assert data.query(jobs, sql).startswith("Query failed")


def test_chart(jobs):
    out = data.chart(jobs, "SELECT service, SUM(revenue) AS rev FROM data GROUP BY 1")
    path = out.split("Chart saved: ")[1]
    assert os.path.getsize(path) > 1000


def test_cli_errors(capsys):
    assert data.main(["profile", "nope"]) == 1
    assert data.main(["import", "missing.csv"]) == 1


def test_delete(jobs):
    assert data.delete(jobs) and data.list_datasets() == []
