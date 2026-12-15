from datetime import datetime, timezone
from os.path import dirname, join, realpath
from tempfile import TemporaryDirectory

import pandas as pd
import pytest

from jamaibase.utils import io

CURR_DIR = dirname(realpath(__file__))
TEST_DATA = [
    {},
    {"x": 9, "y": None, "z": {"a": "test", "b": [1, 2, 3]}},
]


@pytest.mark.parametrize("data", TEST_DATA)
def test_yaml(data):
    assert isinstance(data, dict)
    with TemporaryDirectory(dir=CURR_DIR) as staging_dir:
        assert io.read_yaml(io.dump_yaml(data, join(staging_dir, "test.yaml"))) == data


def test_yaml_validation():
    with pytest.raises((FileNotFoundError, ValueError)):
        io.read_yaml("x")


@pytest.mark.parametrize("data", TEST_DATA)
def test_json(data):
    """Ensures in-memory and file JSON codecs round-trip native values."""
    assert isinstance(data, dict)
    assert io.json_loads(io.json_dumps(data)) == data
    with TemporaryDirectory(dir=CURR_DIR) as staging_dir:
        assert io.read_json(io.dump_json(data, join(staging_dir, "test.json"))) == data


@pytest.mark.parametrize("data", [b'{"n":NaN}', b'{"n":-Infinity}', rb'"\ud800"', b'"\xff"'])
def test_json_rejects_invalid_input(data, tmp_path):
    """Ensures uploaded JSON and SDK files reject invalid JSON numbers and Unicode."""
    with pytest.raises(ValueError):
        io.json_loads(data)
    path = tmp_path / "invalid.json"
    path.write_bytes(data)
    with pytest.raises(ValueError):
        io.read_json(path)


def test_json_storage_formats(tmp_path):
    """Ensures existing timestamps remain readable and exported JSON uses UTF-8 and null."""
    timestamp = datetime(2026, 1, 2, tzinfo=timezone.utc)
    old = io.json_loads(b'{"created_at":"2026-01-02T00:00:00+00:00"}')
    encoded = io.json_loads(io.json_dumps({"created_at": timestamp}))
    assert datetime.fromisoformat(old["created_at"]) == datetime.fromisoformat(
        encoded["created_at"]
    )

    path = tmp_path / "output.json"
    io.dump_json({"雨": float("nan")}, path, indent=2)
    assert path.read_bytes() == '{\n  "雨": null\n}'.encode("utf-8")


def test_csv_to_df():
    data = 'ID,Updated at,col_0,col-1,col2\n06-0d,2024-07-12T06:07:49.711147+00:00,What is the fastest SSD?,"Title: ""Development of 1Tb 4b/cell""","Based"'
    df = io.csv_to_df(data)
    assert df.columns.tolist() == ["ID", "Updated at", "col_0", "col-1", "col2"]
    assert df.iloc[0].tolist() == [
        "06-0d",
        "2024-07-12T06:07:49.711147+00:00",
        "What is the fastest SSD?",
        'Title: "Development of 1Tb 4b/cell"',
        "Based",
    ]

    df = io.csv_to_df(data, column_names=["a", "b ", "c", "d", "e"])
    assert df.columns.tolist() == ["a", "b ", "c", "d", "e"]
    assert df.iloc[0].tolist() == [
        "ID",
        "Updated at",
        "col_0",
        "col-1",
        "col2",
    ]
    assert df.iloc[1].tolist() == [
        "06-0d",
        "2024-07-12T06:07:49.711147+00:00",
        "What is the fastest SSD?",
        'Title: "Development of 1Tb 4b/cell"',
        "Based",
    ]


def test_df_to_csv():
    with TemporaryDirectory() as tmp_dir:
        file_path = join(tmp_dir, "test_import_data_complete.csv")
        data = [
            {
                "ID": "06-0d",
                "Updated at": "2024-07-12T06:07:49.711147+00:00",
                "good": True,
                "words": 5,
                "stars": 0.0,
                "inputs": "",
                "summary": "",
            },
            {
                "ID": "06-1d",
                "Updated at": "2024-07-12T06:07:49.711147+00:00",
                "good": False,
                "words": 5,
                "stars": 1.0,
                "inputs": "我",
                "summary": "",
            },
            {
                "ID": "06-2d",
                "Updated at": "2024-07-12T06:07:49.711147+00:00",
                "good": True,
                "words": 5,
                "stars": 2.0,
                "inputs": '"Arrival" is a film',
                "summary": "",
            },
        ]
        dtypes = {
            "ID": "string",
            "Updated at": "datetime64[ns, UTC]",
            "good": "bool",
            "words": "int32",
            "stars": "float32",
            "inputs": "string",
            "summary": "string",
        }
        df = pd.DataFrame.from_dict(data).astype(dtypes)
        io.df_to_csv(df, file_path)
        with open(file_path, "r") as f:
            recreated_df = io.csv_to_df(f.read())
        assert (df == recreated_df).all(axis=None)


if __name__ == "__main__":
    test_df_to_csv()
