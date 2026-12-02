import csv
import hashlib
from collections import Counter

import pytest

from app.load import MetObject, read_objects, sample_by_department
from data.fetch import checked_csv, sha256_of

COLUMNS = ["Object ID", "Department", "Title", "Object Name", "Culture", "Medium", "Artist Display Name", "Tags"]


def make_objects() -> list[MetObject]:
    sizes = {"Big": 800, "Middle": 150, "Small": 50}
    objects, next_id = [], 1
    for department, size in sizes.items():
        for _ in range(size):
            objects.append(MetObject(next_id, department, f"t{next_id}", f"doc {next_id}"))
            next_id += 1
    return objects


def test_sample_keeps_department_shares():
    sample = sample_by_department(make_objects(), 100, seed=7)
    assert Counter(obj.department for obj in sample) == {"Big": 80, "Middle": 15, "Small": 5}


def test_sample_is_repeatable_for_a_seed_and_changes_with_it():
    objects = make_objects()
    first = sample_by_department(objects, 100, seed=7)
    assert first == sample_by_department(objects, 100, seed=7)
    assert first != sample_by_department(objects, 100, seed=8)


def test_read_objects_drops_rows_without_department(tmp_path):
    path = tmp_path / "objects.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        writer.writerow(["1", "Asian Art", "Horse", "Figure", "China", "Clay", "", ""])
        writer.writerow(["2", " ", "Lost", "Thing", "", "", "", ""])
    objects = read_objects(path)
    assert [(obj.object_id, obj.department) for obj in objects] == [(1, "Asian Art")]


def test_checked_csv_rejects_a_wrong_checksum(tmp_path):
    path = tmp_path / "objects.csv"
    path.write_bytes(b"Object ID\n1\n")
    assert sha256_of(path) == hashlib.sha256(b"Object ID\n1\n").hexdigest()
    with pytest.raises(ValueError):
        checked_csv(path, expected="0" * 64)
