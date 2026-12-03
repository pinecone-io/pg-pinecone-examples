import csv
import gzip
import hashlib
import sys
import urllib.request
from pathlib import Path

REVISION = "c65f8d6041aea7b3bc767a54d93772c3c6a365f6"
URL = f"https://huggingface.co/datasets/metmuseum/openaccess/resolve/{REVISION}/openaccess.csv.gz"
SHA256 = "ea654951c5adbef3f73f2f73f58af8aa9c2954eea49dd1dca811362205003914"
PATH = Path(__file__).resolve().parent / "openaccess-images.csv.gz"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verified_image_csv(path: Path = PATH) -> Path:
    if path.exists() and sha256_of(path) == SHA256:
        return path
    partial = path.with_name(path.name + ".part")
    print(f"downloading {URL}", flush=True)
    try:
        urllib.request.urlretrieve(URL, partial)
        found = sha256_of(partial)
        if found != SHA256:
            raise ValueError(f"{path.name} has sha256 {found}, expected {SHA256}")
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return partial.replace(path)


def image_csv_or_none(path: Path = PATH) -> Path | None:
    try:
        return verified_image_csv(path)
    except (OSError, ValueError) as error:
        print(f"skipping thumbnails, could not get {path.name}: {error}", flush=True)
        return None


def read_image_links(path: Path) -> dict[int, str]:
    csv.field_size_limit(sys.maxsize)
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return {
            int(row["objectID"]): row["primaryImageSmall"]
            for row in csv.DictReader(handle)
            if row.get("primaryImageSmall")
        }


def image_links(path: Path = PATH) -> dict[int, str]:
    found = image_csv_or_none(path)
    return read_image_links(found) if found else {}


if __name__ == "__main__":
    path = verified_image_csv()
    print(f"image csv ready: {path} sha256={sha256_of(path)}")
    sys.exit(0)
