import subprocess
import sys
import traceback
from pathlib import Path

COMPOSE = ["docker", "compose", "-f", str(Path(__file__).resolve().parent / "compose.yaml")]


def compose(*args: str) -> None:
    subprocess.run([*COMPOSE, *args], check=True, capture_output=True, text=True)


def print_logs() -> None:
    logs = subprocess.run([*COMPOSE, "logs", "--tail", "30"], capture_output=True, text=True)
    print(logs.stdout[-4000:] or logs.stderr[-4000:])


def check_main_result() -> None:
    from app.compare import main, short_departments

    results = main()
    not_full = [r.department for r in results if r.count >= 10 and r.pinecone_rows != 10]
    if not_full:
        raise AssertionError(f"pg_pinecone returned fewer than 10 rows in: {', '.join(not_full)}")
    if not short_departments(results, "pgvector"):
        raise AssertionError("pgvector returned 10 rows everywhere, so the filter did not break")
    exact_scans = [r.department for r in results if "seqscan" in r.pinecone_plan.split("+")]
    if exact_scans:
        raise AssertionError(f"pg_pinecone searched without its index in: {', '.join(exact_scans)}")


def load_full_collection() -> None:
    from app.load import load_collection

    load_collection()


STEPS = [
    ("clean", lambda: compose("down", "-v", "--remove-orphans")),
    ("start", lambda: compose("up", "-d", "--wait")),
    ("load", load_full_collection),
    ("main-result", check_main_result),
]


def run_steps() -> int:
    for name, step in STEPS:
        print(f"verify step: {name}", flush=True)
        try:
            step()
        except Exception as error:
            print(f"verify failed at step {name}: {error}")
            if isinstance(error, subprocess.CalledProcessError):
                print(error.stderr[-4000:])
            else:
                traceback.print_exc(limit=3)
            print_logs()
            return 1
    print("verify passed: pg_pinecone used its index and returned 10 rows in every department with at least 10 objects")
    return 0


def main() -> int:
    try:
        return run_steps()
    finally:
        print("verify step: teardown", flush=True)
        subprocess.run([*COMPOSE, "down", "-v", "--remove-orphans"], capture_output=True)


if __name__ == "__main__":
    sys.exit(main())
