import json
import shutil
from pathlib import Path

from conftest import EXAMPLE
from n8n_workflow_clean.cli import main


def test_stdout_mode(capsys):
    assert main([str(EXAMPLE), "-q"]) == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert "pinData" not in data and data["active"] is False


def test_write_in_place_then_check_is_clean(tmp_path, capsys):
    f = tmp_path / "wf.json"
    shutil.copy(EXAMPLE, f)
    assert main([str(f), "--check"]) == 1
    assert json.loads(f.read_text())["active"] is True  # --check never writes
    assert main([str(f), "--write", "-q"]) == 0
    assert main([str(f), "--check"]) == 0
    assert "already clean" in capsys.readouterr().out


def test_out_dir(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    shutil.copy(EXAMPLE, src / "a.json")
    (src / "notes.json").write_text('{"hello": 1}')
    assert main([str(src), "--out", str(tmp_path / "out"), "-q"]) == 0
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["a.json"]


def test_several_files_need_a_mode(tmp_path, capsys):
    for n in "ab":
        shutil.copy(EXAMPLE, tmp_path / f"{n}.json")
    assert main([str(tmp_path)]) == 2
    assert "use --write" in capsys.readouterr().err



def test_skip_unknown_step(capsys):
    assert main([str(EXAMPLE), "--skip", "nope"]) == 2


def test_not_a_workflow_and_missing(tmp_path, capsys):
    f = tmp_path / "x.json"
    f.write_text("[1,2]")
    assert main([str(f)]) == 2
    assert main([str(tmp_path / "nope.json")]) == 2


def test_stdin(monkeypatch, capsys):
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO(EXAMPLE.read_text()))
    assert main(["-", "-q"]) == 0
    assert json.loads(capsys.readouterr().out)["active"] is False


def test_unicode_survives(tmp_path):
    f = tmp_path / "u.json"
    f.write_text(json.dumps({"name": "Rechnung 📄 Größe", "nodes": []}, ensure_ascii=False), encoding="utf-8")
    assert main([str(f), "--write", "-q"]) == 0
    assert "Rechnung 📄 Größe" in f.read_text(encoding="utf-8")


def test_skip_and_placeholder(capsys):
    assert main([str(EXAMPLE), "--skip", "pin-data,secrets", "-q"]) == 0
    assert "pinData" in json.loads(capsys.readouterr().out)
    assert main([str(EXAMPLE), "--placeholder", "<hidden>", "-q"]) == 0
    assert "Bearer <hidden>" in capsys.readouterr().out
