import hashlib
import sys
import urllib.request
from pathlib import Path

COMMIT = "edaffe3e7c98210368be25e6e6be89c1e0776e37"
SHA256 = "e1983a5e63065f0fbb247798132a0be7ec9bc304f62f84af6ddb3bd66e10962f"
URL = f"https://media.githubusercontent.com/media/metmuseum/openaccess/{COMMIT}/MetObjects.csv"
CSV_PATH = Path(__file__).resolve().parent / "MetObjects.csv"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def checked_csv(path: Path, expected: str = SHA256) -> Path:
    found = sha256_of(path)
    if found != expected:
        raise ValueError(f"{path.name} has sha256 {found}, expected {expected}")
    return path


def verified_csv(path: Path = CSV_PATH) -> Path:
    if path.exists() and sha256_of(path) == SHA256:
        return path
    partial = path.with_suffix(".part")
    print(f"downloading {URL}", flush=True)
    urllib.request.urlretrieve(URL, partial)
    try:
        checked_csv(partial)
    except ValueError:
        partial.unlink()
        raise
    return partial.rename(path)


if __name__ == "__main__":
    print(f"csv ready: {verified_csv()}")
    sys.exit(0)
