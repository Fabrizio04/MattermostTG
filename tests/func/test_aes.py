import json
import pytest

from func.aes import (
    get_or_create_aes_key, create_aes_key, aes,
    _get_or_create_fs_key, AesKeyUnavailableError
)

def test_get_or_create_fs_key(monkeypatch, tmp_path):
    monkeypatch.setattr("func.aes.APP_DIR", str(tmp_path))
    
    key_hex = _get_or_create_fs_key()
    assert isinstance(key_hex, str)
    assert len(key_hex) == 64
    
    files = list(tmp_path.glob("*.key"))
    assert len(files) == 1
    
    key_hex_read = _get_or_create_fs_key()
    assert key_hex_read == key_hex

def test_get_or_create_aes_key_headless_with_config(monkeypatch):
    monkeypatch.setenv("HEADLESS", "true")
    
    dummy_key = "a" * 64
    monkeypatch.setattr("func.aes.config", {"AES_ENCRYPTION_KEY": dummy_key})
    
    key = get_or_create_aes_key()
    assert key == dummy_key

def test_get_or_create_aes_key_headless_fallback_fs(monkeypatch, tmp_path):
    monkeypatch.setenv("HEADLESS", "true")
    monkeypatch.setattr("func.aes.config", {})
    monkeypatch.setattr("func.aes.APP_DIR", str(tmp_path))
    
    key = get_or_create_aes_key()
    assert isinstance(key, str)
    assert len(key) == 64

class FakeKeyring:
    def __init__(self):
        self.broken = False
        self.data = {}

    def set_password(self, app, key, value):
        if self.broken:
            raise RuntimeError("no keyring")
        self.data[key] = value

    def get_password(self, app, key):
        if self.broken:
            raise RuntimeError("no keyring")
        return self.data.get(key)

@pytest.fixture
def gui(tmp_path, monkeypatch):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"THEME": "dark"}), encoding="utf-8")
    fake = FakeKeyring()
    monkeypatch.delenv("HEADLESS", raising=False)
    monkeypatch.setattr("sys.argv", ["script.py"])
    monkeypatch.setattr("settings.CONFIG_FILE_PATH", str(cfg))
    monkeypatch.setattr("settings.keyring", fake)
    monkeypatch.setattr("func.aes.keyring", fake)
    return cfg, fake

def _read(cfg):
    return json.loads(cfg.read_text(encoding="utf-8"))

def test_gui_key_is_created_once_in_keyring(gui):
    cfg, fake = gui
    key = get_or_create_aes_key()

    assert len(key) == 64
    assert get_or_create_aes_key() == key
    assert fake.data == {"AES_ENCRYPTION_KEY": key}
    assert _read(cfg) == {"THEME": "dark"}

def test_gui_key_stays_in_file_if_keyring_does_not_save(gui):
    cfg, fake = gui
    # Come un keyring disabilitato: nessun errore, ma nulla viene salvato
    fake.set_password = lambda *args: None
    key = get_or_create_aes_key()

    assert get_or_create_aes_key() == key
    assert _read(cfg) == {"THEME": "dark", "AES_ENCRYPTION_KEY": key}

def test_gui_unreadable_keyring_never_creates_a_key(gui):
    cfg, fake = gui
    fake.data["AES_ENCRYPTION_KEY"] = "b" * 64
    fake.broken = True

    with pytest.raises(AesKeyUnavailableError):
        get_or_create_aes_key()

    assert _read(cfg) == {"THEME": "dark"}
    fake.broken = False
    assert get_or_create_aes_key() == "b" * 64

def test_gui_regeneration_replaces_key_everywhere(gui):
    cfg, fake = gui
    fake.broken = True
    first = create_aes_key()
    assert get_or_create_aes_key() == first

    fake.broken = False
    second = create_aes_key()
    assert second != first
    assert get_or_create_aes_key() == second
    assert fake.data["AES_ENCRYPTION_KEY"] == second
    assert _read(cfg) == {"THEME": "dark"}

@pytest.fixture
def headless(tmp_path, monkeypatch):
    monkeypatch.setenv("HEADLESS", "true")
    monkeypatch.setattr("func.aes.APP_DIR", str(tmp_path))
    monkeypatch.setattr("func.aes._session_key", None)
    return tmp_path

@pytest.mark.parametrize("language, expected", [("it_IT", "a" * 64), ("en_US", "b" * 64), ("fr_FR", "a" * 64)])
def test_headless_migrates_old_key(headless, monkeypatch, language, expected):
    (headless / "chiave_aes.txt").write_text("a" * 64, encoding="utf-8")
    (headless / "aes_key.txt").write_text("b" * 64, encoding="utf-8")
    monkeypatch.setattr("func.aes.get", lambda key, default="None": default)
    monkeypatch.setattr("func.aes.config", {"LANGUAGE": language})

    assert get_or_create_aes_key() == expected
    assert (headless / "mattermosttg.key").read_text(encoding="utf-8") == expected

    # Cambiando lingua la chiave resta la stessa
    monkeypatch.setattr("func.aes.config", {"LANGUAGE": "en_US" if language != "en_US" else "it_IT"})
    assert get_or_create_aes_key() == expected

def test_headless_key_is_stable_if_file_is_not_writable(headless, monkeypatch):
    monkeypatch.setattr("func.aes.config", {})
    monkeypatch.setattr("func.aes.APP_DIR", str(headless / "inesistente"))

    assert get_or_create_aes_key() == get_or_create_aes_key()

def test_headless_unreadable_file_is_not_replaced(headless, monkeypatch):
    monkeypatch.setattr("func.aes.config", {})
    (headless / "mattermosttg.key").write_bytes(b"\xff\xfe\xff")

    with pytest.raises(AesKeyUnavailableError):
        get_or_create_aes_key()

def test_aes_disabled(monkeypatch):
    monkeypatch.setattr("func.aes.config", {"AES_ENCRYPTION_ENABLED": False})
    
    result = aes("test-payload")
    assert result == ""

def test_aes_enabled_encryption(monkeypatch, tmp_path):
    monkeypatch.setattr("func.aes.config", {"AES_ENCRYPTION_ENABLED": True})
    monkeypatch.setenv("HEADLESS", "true")
    monkeypatch.setattr("func.aes.APP_DIR", str(tmp_path))
    
    payload = "Messaggio segreto da cifrare"
    result = aes(payload)
    
    assert isinstance(result, str)
    assert len(result) > 0
    assert result != payload