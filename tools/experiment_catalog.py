"""Generate the static catalog and example from the same registry used by local execution."""

import argparse
import json
from pathlib import Path

from deeptelecom.experiments import builtin_registry, example
from deeptelecom.experiments.templates import traffic, uav_ris

ROOT = Path(__file__).resolve().parents[1]


def generate(check=False):
    files = {
        "studio/public/experiments.json": builtin_registry(web=True).catalog(),
        "examples/ofdm.json": example().model_dump(mode="json"),
        "examples/mobile.json": traffic().model_dump(mode="json", exclude_none=True),
        "examples/uav_ris.json": uav_ris().model_dump(mode="json", exclude_none=True),
    }
    for path, data in files.items():
        dest = ROOT / path
        body = (
            json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
        )
        if check:
            if dest.read_text("utf8") != body:
                raise ValueError(f"{path} is stale; run python -m tools.experiment_catalog")
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(body, "utf8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    generate(parser.parse_args().check)
