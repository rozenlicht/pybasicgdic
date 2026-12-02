"""Defaults file when the working directory cannot be written."""

from pathlib import Path

from basicgdic.session import Session, gui_defaults, iniread, iniwrite, load_layout


def test_iniread_writes_next_to_a_writable_directory(tmp_path):
    ini = iniread(cwd=str(tmp_path))
    assert (tmp_path / "basicgdic_defaults.ini").is_file()
    assert ini["basedir"]["value"] == str(tmp_path)


def test_iniread_uses_a_home_folder_when_cwd_is_readonly(tmp_path, monkeypatch):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o555)
    store = tmp_path / "settings"
    monkeypatch.setattr("basicgdic.session._user_settings_dir", lambda: store)
    try:
        ini = iniread(cwd=str(locked))
    finally:
        locked.chmod(0o755)
    assert (store / "basicgdic_defaults.ini").is_file()
    assert not (locked / "basicgdic_defaults.ini").exists()
    assert ini["basedir"]["value"] == str(Path.home())


def test_startup_text_is_read_as_utf8(tmp_path, monkeypatch):
    """Windows otherwise uses the ANSI code page, and cp950 cannot read the layout."""
    seen = []
    real_open = Path.open
    real_read = Path.read_text
    real_write = Path.write_text

    def open_spy(self, *args, **kwargs):
        if self.name == "gui_layout.json":
            seen.append(kwargs.get("encoding"))
        return real_open(self, *args, **kwargs)

    def read_spy(self, *args, **kwargs):
        if self.name in {"basicgdic_defaults.ini", "colormaps.json"}:
            seen.append(kwargs.get("encoding"))
        return real_read(self, *args, **kwargs)

    def write_spy(self, *args, **kwargs):
        if self.name == "basicgdic_defaults.ini":
            seen.append(kwargs.get("encoding"))
        return real_write(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_spy)
    monkeypatch.setattr(Path, "read_text", read_spy)
    monkeypatch.setattr(Path, "write_text", write_spy)
    load_layout()
    gui_defaults()
    Session(cwd=str(tmp_path))
    layout = next(o for o in load_layout()["objects"] if "—" in json_text(o))
    assert "—" in str(layout)
    assert seen
    assert set(seen) == {"utf-8"}


def json_text(obj):
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        return " ".join(json_text(v) for v in obj.values())
    if isinstance(obj, list):
        return " ".join(json_text(v) for v in obj)
    return ""


def test_iniwrite_uses_utf8(tmp_path):
    path = tmp_path / "dicoptions.ini"
    iniwrite(path, {"note": {"type": "String", "value": "mem — fast"}})
    assert path.read_text(encoding="utf-8").splitlines()[-2] == "note:String = mem — fast"
