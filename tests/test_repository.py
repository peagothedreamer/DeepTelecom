import subprocess

from scripts import check_repository as check


def test_zip_in_another_checkout(tmp_path, monkeypatch):
    root = tmp_path / "DeepTelecom"
    root.mkdir()
    monkeypatch.setattr(check, "ROOT", root)
    (tmp_path / ".git").mkdir()
    (root / "__pycache__").mkdir()
    (root / "__pycache__/ignored.pyc").touch()
    (root / ".env.local").touch()
    (root / "README.md").write_text("[Guide](missing.md)")
    db = root / "studio/backend/material-database.json"
    db.parent.mkdir(parents=True)
    db.write_text('{"materials":[]}')
    names = set(check.source_files())
    assert names == {"README.md", ".env.local", "studio/backend/material-database.json"}
    assert check.verify(names) == [
        (".env.local", "local or nonregular file"),
        ("README.md", "missing link missing.md"),
    ]


def test_git_includes_new_sources_only_on_request(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "ROOT", tmp_path)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "README.md").touch()
    subprocess.run(["git", "add", "README.md"], cwd=tmp_path, check=True)
    (tmp_path / "model.py").touch()
    assert list(check.source_files()) == ["README.md"]
    assert set(check.source_files(include_new=True)) == {"README.md", "model.py"}
    (tmp_path / "README.md").rename(tmp_path / "guide.md")
    assert list(check.source_files()) == ["README.md"]
    assert set(check.source_files(include_new=True)) == {"guide.md", "model.py"}
