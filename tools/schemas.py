"""Refresh the shipped SDK schema and preset examples from the installed source tree."""

import json
from pathlib import Path

from deeptelecom.config import SimulationConfig, load_config

ROOT = Path(__file__).resolve().parents[1]


def main():
    config = SimulationConfig.model_json_schema()
    config["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    config["$id"] = "urn:deeptelecom:config:v1"
    presets = {
        "munich" if name == "city" else name: load_config(
            ROOT / "configs" / f"{name}.yaml"
        ).model_dump(mode="json")
        for name in ("indoor", "uav", "ris", "outdoor", "city", "blocked", "reflector")
    }
    path = ROOT / "schemas" / "generate.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(
        json.dumps({"schema": config, "presets": presets}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
