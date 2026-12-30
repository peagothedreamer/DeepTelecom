import json

import pytest
import yaml

from scripts.verify_claims import ROOT, _windows_notices, audit, main


def test_unverified_desktop_cannot_leave_build_workspace(tmp_path, monkeypatch):
    from scripts import verify_bundles
    from studio.release.build_desktop import EXE, _checked_copy

    exe = tmp_path / EXE
    exe.write_bytes(b"incomplete bundle")
    dest = tmp_path / "drop"

    def reject(root, path, claims):
        assert root == ROOT and not claims["windows_runtime"]["redistribution_authorized"]
        return {"status": "FAIL", "native_differences": ["runtime/python312.dll"]}

    monkeypatch.setattr(verify_bundles, "inspect_desktop", reject)
    with pytest.raises(ValueError, match="runtime/python312.dll"):
        _checked_copy(ROOT, exe, dest)
    assert not dest.exists()


@pytest.fixture
def claims():
    return json.loads((ROOT / "registry/claims.json").read_bytes())


def test_release_and_paper_have_separate_evidence(claims):
    report = audit(claims)
    assert report["local_consistency"] == "PASS"
    assert report["release"] == report["paper_reproduction"] == "BLOCKED"
    assert report["partial_metadata"]["status"] == report["payload_validation"] == "NOT_RUN"
    assert claims["dataset"]["samples"] == 44988
    paper = claims["papers"]["extension"]
    assert (paper["reported_samples"], paper["reported_scenes"]) == (50000, 10)
    assert paper["figure_10"]["split_counts"] == [5296, 662, 662]
    assert main(["--require-release"]) == 2


@pytest.mark.parametrize(
    "key, value",
    [
        ("platform.version", "0.0.0"),
        ("code.version", "0.0.0"),
        ("contracts.project", 2),
        ("contracts.experiment", 2),
        ("contracts.tensor", 2),
        ("pages.remote_compute", True),
        ("pages.batch_only", False),
        ("pages.procedural_scenes", False),
        ("pages.scope", "all"),
        ("pages.code_upload", True),
        ("pages.deployment_verified", True),
        ("platform.released", True),
        ("platform.code_license", "Apache-2.0"),
        ("platform.physical_validation", "measured"),
        ("dataset.samples", 50000),
        ("dataset.official_split", "paper"),
        ("dataset.redistribution_authorized", True),
        ("dataset.payload_license", "MIT"),
        ("dataset.hf_revision", "main"),
        ("dataset.contracts.dtuav-floor-wall-24key-v1.keys", 32),
        ("papers.extension.mapping_to_partial", "subset"),
        ("papers.extension.main_result_reproduced", True),
        ("papers.extension.figure_6.original_figure_reproduced", True),
        ("papers.extension.figure_6.nominal_line_spacing_hz", 25),
        ("papers.extension.figure_6.missing", []),
        ("papers.extension.figure_10.split_counts", [6620, 662, 662]),
    ],
)
def test_metadata_drift_is_rejected(claims, key, value):
    row = claims
    *fields, last = key.split(".")
    for field in fields:
        row = row[field]
    row[last] = value
    with pytest.raises(ValueError):
        audit(claims)


def test_missing_frozen_inputs_fail_without_fetch(tmp_path):
    out = tmp_path / "audit.json"
    assert main(["--partial-root", str(tmp_path), "--out", str(out)]) == 1
    assert json.loads(out.read_bytes())["local_consistency"] == "FAIL"
    with pytest.raises(FileExistsError):
        main(["--out", str(out)])


def test_profile_comparison_rejects_unpinned_wheel_before_reading_members(tmp_path):
    wheel, report = tmp_path / "profiles.whl", tmp_path / "audit.json"
    wheel.write_bytes(b"not a reference wheel")
    assert main(["--sionna-wheel", str(wheel), "--out", str(report)]) == 1
    assert "wheel digest" in json.loads(report.read_bytes())["error"]


def test_native_notice_integrity_and_vc_review_are_independent():
    rights = yaml.safe_load((ROOT / "registry/rights_manifest.yaml").read_bytes())
    runtime = rights["windows_runtime"]
    result = _windows_notices(runtime)
    assert result["review"] == result["microsoft_vc"] == "pending"
    assert result["redistribution_authorized"] is False
    assert "zlib-1.3.1.txt" in result["notices"] and "zlib-1.3.2.txt" in result["notices"]
    runtime["microsoft_vc"]["redistribution_authorized"] = True
    with pytest.raises(ValueError, match="Microsoft redistribution"):
        _windows_notices(runtime)
    runtime["microsoft_vc"]["redistribution_authorized"] = False
    runtime["notices"]["libffi-3.4.2"]["sha256_lf"] = "1" * 64
    with pytest.raises(ValueError, match="notice digest"):
        _windows_notices(runtime)
