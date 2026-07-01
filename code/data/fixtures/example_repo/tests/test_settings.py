from src.settings import load_config


def test_load_config_uses_basic_default(monkeypatch):
    monkeypatch.delenv("CONFIG_MODE", raising=False)
    assert load_config()["mode"] == "basic"

