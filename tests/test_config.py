"""Ayarların ve verilerin eski sürümün proje klasöründen yerel klasöre taşınması."""

from app.config import migrate_legacy_files


def _old_layout(project):
    (project / "data").mkdir(parents=True)
    (project / ".env").write_text("PORT='5252'\n")
    (project / "data" / "cameras.json").write_text("[]")
    (project / "data" / "session.key").write_text("anahtar")


def test_settings_and_data_move_out_of_the_project_folder(tmp_path):
    project, local = tmp_path / "proje", tmp_path / "yerel"
    _old_layout(project)
    moved = migrate_legacy_files(project, local / "settings.env", local / "data", panel_running=lambda _: False)
    assert len(moved) == 3
    assert (local / "settings.env").read_text() == "PORT='5252'\n"
    assert (local / "data" / "cameras.json").read_text() == "[]"
    # Eşitlenen proje klasöründe ayar ve veri kalmaz
    assert not (project / ".env").exists() and not (project / "data").exists()


def test_nothing_moves_while_a_panel_still_uses_the_old_files(tmp_path):
    project, local = tmp_path / "proje", tmp_path / "yerel"
    _old_layout(project)
    assert migrate_legacy_files(project, local / "settings.env", local / "data", panel_running=lambda _: True) == []
    assert (project / ".env").exists() and not local.exists()


def test_existing_new_files_are_kept_and_old_copies_removed(tmp_path):
    project, local = tmp_path / "proje", tmp_path / "yerel"
    _old_layout(project)
    (local / "data").mkdir(parents=True)
    (local / "settings.env").write_text("PORT='9000'\n")
    (local / "data" / "cameras.json").write_text('[{"yeni": true}]')
    migrate_legacy_files(project, local / "settings.env", local / "data", panel_running=lambda _: False)
    assert (local / "settings.env").read_text() == "PORT='9000'\n"
    assert (local / "data" / "cameras.json").read_text() == '[{"yeni": true}]'
    assert (local / "data" / "session.key").exists()
    assert not (project / ".env").exists() and not (project / "data").exists()
