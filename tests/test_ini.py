"""Defaults file when the working directory cannot be written."""

from pathlib import Path

from basicgdic.session import iniread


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
