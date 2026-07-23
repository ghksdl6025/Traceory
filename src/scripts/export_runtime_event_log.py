import argparse
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from orchestration.runtime_event_log import export_runtime_event_log


def main() -> None:
    argparse.ArgumentParser(
        description="Merge runtime trace CSV files into logs/runtime_event_log.csv."
    ).parse_args()
    rows = export_runtime_event_log()
    print(f"Exported {len(rows)} runtime events to logs/runtime_event_log.csv")


if __name__ == "__main__":
    main()
