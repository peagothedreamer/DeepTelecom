"""Create a Studio module from the tested link-margin example. No package downloads."""

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def create(root: Path, name: str, label: str, zh: str):
    if (
        not re.fullmatch("[a-z][a-z0-9_]{0,31}", name)
        or name in {"native", "scene"}
        or not label.strip()
        or not zh.strip()
    ):
        raise ValueError("Use a lowercase module ID and two nonempty labels")
    backend = root / "studio/backend"
    path = backend / "modules.json"
    original = path.read_bytes()
    registry = json.loads(original)
    dest = backend / "workflows" / f"{name}.py"
    if name in registry or dest.exists():
        raise FileExistsError(f"Module already exists: {name}")
    registry[name] = dict(
        label=label,
        zh=zh,
        engine="NumPy",
        description="Compare reference SINR against a threshold.",
        info="计算参考 SINR 与目标值的差。",
        shared_description="Measure SINR margin along the active track.",
        shared_info="计算当前轨迹各帧的 SINR 余量。",
        shared_in_browser=False,
        scene_handler=True,
    )
    source = (root / "examples/link_margin.py").read_bytes()
    encoded = (json.dumps(registry, indent=2, ensure_ascii=False) + "\n").encode()
    # Do not clobber an existing workflow, or a concurrent registration.
    temp = path.with_suffix(".json.new")
    lock = temp.open("xb")
    try:
        with lock:
            if path.read_bytes() != original:
                raise RuntimeError("Module registry changed. Retry with current sources.")
            lock.write(encoded)
        target = dest.open("xb")
        try:
            with target:
                target.write(source)
            temp.replace(path)
        except OSError:
            dest.unlink()
            raise
    finally:
        temp.unlink(missing_ok=True)
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id")
    parser.add_argument("--label", required=True)
    parser.add_argument("--zh", required=True)
    args = parser.parse_args()
    print(create(ROOT, args.id, args.label, args.zh).relative_to(ROOT))
