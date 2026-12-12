import pytest

from steadyclick.core.macro import ClickStep, DelayStep, Macro
from steadyclick.core.profiles import MacroStore, default_macros_path


def sample(name="demo", loops=2):
    return Macro(
        name,
        steps=(ClickStep(), DelayStep(120)),
        loops=loops,
    )


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "macros.json"
    store = MacroStore(path)
    assert store.list_names() == []
    store.save(sample())
    assert store.list_names() == ["demo"]
    assert store.get("demo") == sample()
    assert store.get("missing") is None


def test_persists_across_instances(tmp_path):
    path = tmp_path / "macros.json"
    MacroStore(path).save(sample())
    reopened = MacroStore(path)
    assert reopened.get("demo") == sample()
    assert reopened.load_errors == []


def test_upsert_replaces_same_name(tmp_path):
    store = MacroStore(tmp_path / "macros.json")
    store.save(sample(loops=1))
    store.save(sample(loops=5))
    assert store.list_names() == ["demo"]
    assert store.get("demo").loops == 5


def test_delete(tmp_path):
    store = MacroStore(tmp_path / "macros.json")
    store.save(sample())
    assert store.delete("demo") is True
    assert store.delete("demo") is False
    assert store.list_names() == []


def test_corrupt_file_recovers_empty_with_backup(tmp_path):
    path = tmp_path / "macros.json"
    path.write_text("{ not json !!!", encoding="utf-8")
    store = MacroStore(path)
    assert store.list_names() == []
    assert store.load_errors
    assert list(tmp_path.glob("*.bak"))
    # Still usable afterwards.
    store.save(sample())
    assert MacroStore(path).get("demo") == sample()


def test_one_bad_profile_does_not_lose_good_ones(tmp_path):
    path = tmp_path / "macros.json"
    store = MacroStore(path)
    store.save(sample("good"))
    # Hand-corrupt a second profile into the file.
    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    data["macros"].append({"name": "bad", "loops": 1, "steps": [{"type": "explode"}]})
    path.write_text(json.dumps(data), encoding="utf-8")

    reopened = MacroStore(path)
    assert reopened.list_names() == ["good"]
    assert reopened.load_errors


def test_failed_save_preserves_previous_file(tmp_path, monkeypatch):
    path = tmp_path / "macros.json"
    store = MacroStore(path)
    store.save(sample(loops=1))
    before = path.read_text(encoding="utf-8")

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr("os.replace", boom)
    with pytest.raises(OSError):
        store.save(sample(loops=9))
    assert path.read_text(encoding="utf-8") == before


def test_named_boxes_round_trip_and_clamp(tmp_path):
    path = tmp_path / "macros.json"
    store = MacroStore(path)
    assert store.list_box_names() == []
    assert store.get_box("missing") is None
    store.save_box("login area", (-5, 10, 0, 999999))
    assert store.get_box("login area") == (0, 10, 1, 100_000)
    assert MacroStore(path).list_box_names() == ["login area"]
    assert store.delete_box("login area") is True
    assert store.delete_box("login area") is False


def test_boxes_coexist_with_macros_and_legacy_files(tmp_path):
    path = tmp_path / "macros.json"
    store = MacroStore(path)
    store.save(sample("demo"))
    store.save_box("corner", (1, 2, 3, 4))
    reopened = MacroStore(path)
    assert reopened.get("demo") == sample("demo")
    assert reopened.get_box("corner") == (1, 2, 3, 4)

    # Legacy file without a "boxes" key loads with an empty box map.
    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    del data["boxes"]
    path.write_text(json.dumps(data), encoding="utf-8")
    legacy = MacroStore(path)
    assert legacy.list_box_names() == []
    assert legacy.get("demo") == sample("demo")


def test_metadata_round_trip_folder_favorite_touch(tmp_path):
    from datetime import datetime

    path = tmp_path / "macros.json"
    store = MacroStore(path)
    store.save(sample("alpha"))
    store.set_folder("alpha", "Work")
    store.set_favorite("alpha", True)
    store.touch("alpha")

    meta = store.metadata("alpha")
    assert meta.folder == "Work"
    assert meta.favorite is True
    parsed = datetime.fromisoformat(meta.last_used)  # must parse as ISO timestamp
    assert parsed.tzinfo is not None

    reopened = MacroStore(path)
    assert reopened.metadata("alpha") == meta
    assert reopened.list_folders() == ["Work"]


def test_metadata_defaults_and_clear_folder(tmp_path):
    store = MacroStore(tmp_path / "macros.json")
    store.save(sample("alpha"))
    meta = store.metadata("alpha")
    assert (meta.folder, meta.favorite, meta.last_used) == ("", False, "")
    assert store.metadata("missing").folder == ""
    store.set_folder("alpha", "Work")
    store.set_folder("alpha", "   ")  # blank clears the folder
    assert store.metadata("alpha").folder == ""
    assert store.list_folders() == []


def test_delete_macro_removes_its_metadata(tmp_path):
    path = tmp_path / "macros.json"
    store = MacroStore(path)
    store.save(sample("alpha"))
    store.set_folder("alpha", "Work")
    store.set_favorite("alpha", True)
    assert store.delete("alpha") is True
    reopened = MacroStore(path)
    assert reopened.list_folders() == []
    assert reopened.metadata("alpha").favorite is False


def test_rename_macro_carries_metadata(tmp_path):
    path = tmp_path / "macros.json"
    store = MacroStore(path)
    store.save(sample("alpha"))
    store.set_folder("alpha", "Work")
    store.set_favorite("alpha", True)
    assert store.rename("alpha", "beta") is True
    assert store.rename("missing", "x") is False
    assert store.rename("beta", "beta") is False  # target exists (itself)
    reopened = MacroStore(path)
    assert reopened.get("beta") == sample("alpha").__class__(
        "beta", steps=sample("alpha").steps, loops=sample("alpha").loops
    )
    assert reopened.metadata("beta").folder == "Work"
    assert reopened.metadata("beta").favorite is True


def test_corrupt_metadata_degrades_without_losing_macros(tmp_path):
    import json

    path = tmp_path / "macros.json"
    store = MacroStore(path)
    store.save(sample("alpha"))
    data = json.loads(path.read_text(encoding="utf-8"))
    data["meta"] = {"alpha": {"folder": 123, "favorite": "yes", "last_used": 42}}
    path.write_text(json.dumps(data), encoding="utf-8")

    reopened = MacroStore(path)
    assert reopened.get("alpha") == sample("alpha")
    meta = reopened.metadata("alpha")
    assert (meta.folder, meta.favorite, meta.last_used) == ("", False, "")
    assert reopened.load_errors


def test_default_path_is_next_to_config():
    p = default_macros_path()
    assert p.name == "macros.json"
    assert "steadyclick" in str(p).lower()
