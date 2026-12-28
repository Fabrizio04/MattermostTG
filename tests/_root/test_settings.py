import os
import json
import pytest
import settings

from unittest.mock import patch, MagicMock

def test_load_settings_file_exists(tmp_path):
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps({"MATTERMOST_WS_URL": "wss://test.com", "THEME": "dark"}), encoding="utf-8")

    with patch("settings.CONFIG_FILE_PATH", str(cfg_file)), \
         patch("keyring.get_password", return_value=None):
        
        settings.load_settings()
        assert settings.config["MATTERMOST_WS_URL"] == "wss://test.com"
        assert settings.config["THEME"] == "dark"

def test_load_settings_headless_mode():
    args = MagicMock()
    args.headless = True
    args.config = ""
    args.ws_url = "wss://headless.com"
    args.token = "mm_token_123"
    args.bot_token = "tg_token_456"
    args.chat_id = "chat_789"
    args.excluded_senders = ""
    args.excluded_channels = ""
    args.echo_suppression = True
    args.anonymous_mode = False
    args.include_sender = True
    args.include_channel = True
    args.include_message = True
    args.aes_enabled = False
    args.aes_key = "aes_key_abc"
    args.ws_val = 5
    args.retry_val = 10
    args.attempts_val = 5
    args.tg_http_val = 5
    args.log_level = "INFO"
    args.lang = "it"
    args.port = 8080
    args.http_user = "admin"
    args.http_pass = "password"

    settings.load_settings(args)
    assert settings.config["MATTERMOST_WS_URL"] == "wss://headless.com"
    assert settings.config["MATTERMOST_TOKEN"] == "mm_token_123"
    assert settings.config["PORT"] == 8080

def test_load_settings_headless_custom_config(tmp_path):
    cfg_file = tmp_path / "custom_config.json"
    cfg_file.write_text(json.dumps({"MATTERMOST_WS_URL": "wss://custom.com"}), encoding="utf-8")

    args = MagicMock()
    args.headless = True
    args.config = str(cfg_file)

    settings.load_settings(args)
    assert settings.config["MATTERMOST_WS_URL"] == "wss://custom.com"

def test_save_settings(tmp_path):
    cfg_file = tmp_path / "config.json"

    with patch("settings.CONFIG_FILE_PATH", str(cfg_file)), \
         patch("keyring.set_password") as mock_set_key:
        
        settings.save_settings(
            {
                "MATTERMOST_WS_URL": "wss://save.com",
                "MATTERMOST_TOKEN": "mm_t",
                "TELEGRAM_CHAT_ID": "12345",
                "TELEGRAM_BOT_TOKEN": "tg_t",
                "EXCLUDED_SENDERS": "user1",
                "EXCLUDED_CHANNELS": "chan1",
                "ECHO_SUPPRESSION_ENABLED": True,
                "ANONYMOUS_MODE": False,
                "INCLUDE_SENDER": True,
                "INCLUDE_CHANNEL": True,
                "INCLUDE_MESSAGE": True,
                "AES_ENCRYPTION_ENABLED": False,
                "ALWAYS_ON_TOP": False,
                "WS_RECONNECT_TIMEOUT": 5,
                "RETRY_LOGIC_TIMEOUT": 10,
                "RETRY_LOGIC_MAX_ATTEMPTS": 5,
                "TG_HTTP_TIMEOUT": 5,
                "LOG_LEVEL": "INFO",
                "THEME": "dark",
                "LANGUAGE": "en"
            }
        )

        assert cfg_file.exists()
        saved_data = json.loads(cfg_file.read_text(encoding="utf-8"))
        assert saved_data["MATTERMOST_WS_URL"] == "wss://save.com"
        assert saved_data["THEME"] == "dark"
        assert mock_set_key.call_count == 2

class FakeKeyring:
    def __init__(self, broken=False):
        self.broken = broken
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
def sensitive(tmp_path, monkeypatch):
    cfg = tmp_path / "config.json"
    fake = FakeKeyring()
    monkeypatch.setattr("settings.CONFIG_FILE_PATH", str(cfg))
    monkeypatch.setattr("settings.keyring", fake)
    monkeypatch.setattr("settings.config", {})
    monkeypatch.setattr("settings._unread_tokens", set())
    return cfg, fake

def _read(cfg):
    return json.loads(cfg.read_text(encoding="utf-8"))

def test_sensitive_data_goes_only_to_keyring(sensitive):
    cfg, fake = sensitive
    with patch("settings._save", wraps=settings._save) as mock_save:
        settings.save_settings({"MATTERMOST_TOKEN": "mm", "TELEGRAM_BOT_TOKEN": "tg", "AES_ENCRYPTION_KEY": "k", "THEME": "dark"})
        # I token non passano mai dal file, nemmeno temporaneamente
        mock_save.assert_called_once()
        assert mock_save.call_args.args[0] == {"THEME": "dark"}

    assert fake.data == {"MATTERMOST_TOKEN": "mm", "TELEGRAM_BOT_TOKEN": "tg", "AES_ENCRYPTION_KEY": "k"}
    assert settings.config["MATTERMOST_TOKEN"] == "mm"
    assert settings.has_plaintext_sensitive_data() is False

def test_sensitive_data_stays_in_file_without_keyring(sensitive, monkeypatch):
    cfg, fake = sensitive
    fake.broken = True
    settings.save_settings({"MATTERMOST_TOKEN": "mm", "TELEGRAM_BOT_TOKEN": "tg", "THEME": "dark"})
    assert settings.has_plaintext_sensitive_data() is True

    # Riavvio
    monkeypatch.setattr("settings.config", {})
    settings.load_settings()
    assert settings.config["MATTERMOST_TOKEN"] == "mm"
    assert settings.config["TELEGRAM_BOT_TOKEN"] == "tg"

def test_file_token_wins_over_old_keyring_value(sensitive):
    cfg, fake = sensitive
    fake.data = {"MATTERMOST_TOKEN": "vecchio", "TELEGRAM_BOT_TOKEN": "tg"}
    cfg.write_text(json.dumps({"MATTERMOST_TOKEN": "nuovo"}), encoding="utf-8")

    settings.load_settings()
    assert settings.config["MATTERMOST_TOKEN"] == "nuovo"
    assert settings.config["TELEGRAM_BOT_TOKEN"] == "tg"

def test_sensitive_data_returns_to_keyring(sensitive):
    cfg, fake = sensitive
    fake.broken = True
    settings.save_settings({"MATTERMOST_TOKEN": "mm", "AES_ENCRYPTION_KEY": "k"})
    # La chiave AES non è nei dati salvati dalla UI, ma non deve andare persa
    settings.save_settings({"MATTERMOST_TOKEN": "mm", "THEME": "dark"})
    assert _read(cfg) == {"MATTERMOST_TOKEN": "mm", "AES_ENCRYPTION_KEY": "k", "THEME": "dark"}

    fake.broken = False
    settings.save_settings({"MATTERMOST_TOKEN": "mm", "THEME": "dark"})
    assert _read(cfg) == {"THEME": "dark"}
    assert fake.data == {"MATTERMOST_TOKEN": "mm", "AES_ENCRYPTION_KEY": "k"}

def test_locked_keyring_at_startup_does_not_erase_tokens(sensitive):
    cfg, fake = sensitive
    fake.data = {"MATTERMOST_TOKEN": "mm", "TELEGRAM_BOT_TOKEN": "tg"}
    fake.broken = True
    settings.load_settings()
    assert settings.config["MATTERMOST_TOKEN"] == ""

    # Cambio tema con i token vuoti in memoria: prima con keyring bloccato, poi sbloccato
    settings.save_settings({"MATTERMOST_TOKEN": "", "TELEGRAM_BOT_TOKEN": "", "THEME": "dark"})
    assert _read(cfg) == {"THEME": "dark"}
    fake.broken = False
    settings.save_settings({"MATTERMOST_TOKEN": "", "TELEGRAM_BOT_TOKEN": "", "THEME": "light"})
    assert fake.data == {"MATTERMOST_TOKEN": "mm", "TELEGRAM_BOT_TOKEN": "tg"}
    assert settings.config["MATTERMOST_TOKEN"] == "mm"

    # Con il keyring leggibile, un token svuotato dall'utente viene davvero cancellato
    settings.save_settings({"MATTERMOST_TOKEN": "", "TELEGRAM_BOT_TOKEN": "tg"})
    assert fake.data["MATTERMOST_TOKEN"] == ""

@pytest.mark.skipif(os.name != "posix", reason="permessi POSIX")
def test_config_file_is_private(sensitive):
    cfg, _ = sensitive
    cfg.write_text("{}", encoding="utf-8")
    cfg.chmod(0o644)
    settings.save_settings({"THEME": "dark"})
    assert cfg.stat().st_mode & 0o777 == 0o600

def test_validate_config_valid_cases():
    valid_configs = [
        {},
        {"THEME": "light", "LOG_LEVEL": "DEBUG"},
        {"MATTERMOST_WS_URL": "wss://test.mattermost.com", "WS_RECONNECT_TIMEOUT": 10},
        {"TELEGRAM_CHAT_ID": 12345678, "ANONYMOUS_MODE": True, "LANGUAGE": "it_IT"},
        {"MATTERMOST_TOKEN": "secret_token_123"}
    ]
    for cfg in valid_configs:
        assert settings.validate_config(cfg) is True

def test_validate_config_non_dict_input():
    assert settings.validate_config(None) is False
    assert settings.validate_config("not_a_dict") is False
    assert settings.validate_config([1, 2, 3]) is False

def test_validate_config_unknown_keys():
    assert settings.validate_config({"CHIAVE_SCONOSCIUTA": "valore"}) is False

@pytest.mark.parametrize("key,value", [
    ("MATTERMOST_WS_URL", "http://not-a-websocket.com"),  # URL non ws:// o wss://
    ("WS_RECONNECT_TIMEOUT", "10"),                       # Stringa anziché intero
    ("RETRY_LOGIC_TIMEOUT", 15.5),                        # Float anziché intero
    ("ECHO_SUPPRESSION_ENABLED", "True"),                 # Stringa anziché booleano
    ("LOG_LEVEL", "SUPER_DEBUG"),                         # Log level inesistente
    ("THEME", "neon"),                                    # Tema inesistente
    ("LANGUAGE", "en-US"),                                # Formato BCP 47 errato (deve essere underscore it_IT)
    ("LANGUAGE", "italiano"),                             # Formato errato
    ("LANGUAGE", 123),                                    # Tipo errato per la lingua
    ("TELEGRAM_CHAT_ID", [12345]),                        # Lista non ammessa per il chat ID
    ("EXCLUDED_SENDERS", 999),                            # Intero anziché stringa
])
def test_validate_config_invalid_values(key, value):
    config_to_test = {key: value}
    assert settings.validate_config(config_to_test) is False

def test_reset_settings():
    with patch("settings.get_system_locale", return_value="it"):
        settings.reset_settings()
        assert settings.config["MATTERMOST_WS_URL"] == ""
        assert settings.config["THEME"] == "light"
        assert settings.config["ECHO_SUPPRESSION_ENABLED"] is True

def test_private_save_writes_json(tmp_path):
    target_file = tmp_path / "subdir" / "settings.json"
    target_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {"THEME": "dark", "PORT": 8081}

    settings._save(payload, str(target_file))

    assert target_file.exists()
    assert json.loads(target_file.read_text(encoding="utf-8")) == payload

def test_save_settings_headless_cli_arg(tmp_path, monkeypatch):
    custom_cfg = tmp_path / "cli_config.json"
    custom_cfg.write_text(json.dumps({"THEME": "light"}), encoding="utf-8")
    default_cfg = tmp_path / "default_config.json"
    default_cfg.write_text(json.dumps({"THEME": "light"}), encoding="utf-8")

    monkeypatch.setattr("sys.argv", ["app.py", "--headless", "--config", str(custom_cfg)])

    with patch("settings.CONFIG_FILE_PATH", str(default_cfg)):
        settings.save_settings_headless({"THEME": "dark"})

    assert json.loads(custom_cfg.read_text(encoding="utf-8")) == {"THEME": "dark"}
    assert json.loads(default_cfg.read_text(encoding="utf-8")) == {"THEME": "light"}

def test_save_settings_headless_env_and_fallback(tmp_path, monkeypatch):
    env_cfg = tmp_path / "env_config.json"
    env_cfg.write_text(json.dumps({"THEME": "light"}), encoding="utf-8")
    default_cfg = tmp_path / "default_config.json"
    default_cfg.write_text(json.dumps({"THEME": "light"}), encoding="utf-8")

    # 1. Usa CONFIG_PATH dall'ambiente se presente ed esistente
    monkeypatch.setattr("sys.argv", ["app.py", "--headless"])
    monkeypatch.setenv("CONFIG_PATH", str(env_cfg))

    with patch("settings.CONFIG_FILE_PATH", str(default_cfg)):
        settings.save_settings_headless({"LOG_LEVEL": "DEBUG"})

    assert json.loads(env_cfg.read_text(encoding="utf-8")) == {"THEME": "light", "LOG_LEVEL": "DEBUG"}

    # 2. Se CONFIG_PATH non esiste, fa fallback su CONFIG_FILE_PATH
    missing_env_cfg = tmp_path / "missing_env.json"
    monkeypatch.setenv("CONFIG_PATH", str(missing_env_cfg))

    with patch("settings.CONFIG_FILE_PATH", str(default_cfg)):
        settings.save_settings_headless({"LOG_LEVEL": "ERROR"})

    assert json.loads(default_cfg.read_text(encoding="utf-8")) == {"THEME": "light", "LOG_LEVEL": "ERROR"}

def test_save_settings_headless_partial_keeps_other_keys(tmp_path, monkeypatch):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"MATTERMOST_TOKEN": "tk", "LOG_LEVEL": "INFO", "PORT": 9000}), encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["app.py", "--headless", "--config", str(cfg)])

    settings.save_settings_headless({"LOG_LEVEL": "DEBUG"})

    assert json.loads(cfg.read_text(encoding="utf-8")) == {"MATTERMOST_TOKEN": "tk", "LOG_LEVEL": "DEBUG", "PORT": 9000}

def test_save_settings_headless_corrupt_file_uses_memory(tmp_path, monkeypatch):
    cfg = tmp_path / "config.json"
    cfg.write_text("{rotto", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["app.py", "--headless", "--config", str(cfg)])
    monkeypatch.setattr("settings.config", {"MATTERMOST_TOKEN": "tk", "LOG_LEVEL": "INFO"})

    settings.save_settings_headless({"LOG_LEVEL": "DEBUG"})

    assert json.loads(cfg.read_text(encoding="utf-8")) == {"MATTERMOST_TOKEN": "tk", "LOG_LEVEL": "DEBUG"}

def test_save_settings_headless_result(tmp_path, monkeypatch):
    cfg = tmp_path / "config.json"
    cfg.write_text("{}", encoding="utf-8")
    default_cfg = tmp_path / "default.json"
    default_cfg.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("settings.CONFIG_FILE_PATH", str(default_cfg))
    monkeypatch.delenv("CONFIG_PATH", raising=False)

    # Nessun file indicato: solo memoria, il file di default non va toccato
    monkeypatch.setattr("sys.argv", ["app.py", "--headless"])
    assert settings.save_settings_headless({"THEME": "dark"}) == "memory"
    assert default_cfg.read_text(encoding="utf-8") == "{}"

    monkeypatch.setattr("sys.argv", ["app.py", "--headless", f"--config={cfg}"])
    assert settings.save_settings_headless({"THEME": "dark"}) == "file"
    assert json.loads(cfg.read_text(encoding="utf-8")) == {"THEME": "dark"}

    with patch("settings.json.dump", side_effect=OSError("sola lettura")):
        assert settings.save_settings_headless({"THEME": "light"}) == "error"

@pytest.fixture
def headless_files(tmp_path, monkeypatch):
    for env in settings.HEADLESS_OPTIONS.values():
        if env:
            monkeypatch.delenv(env, raising=False)
    monkeypatch.setattr("settings.config", {})
    monkeypatch.setattr("settings.CONFIG_FILE_PATH", str(tmp_path / "default.json"))
    monkeypatch.setattr("func.i18n.get", lambda key, default="None": key + " {options}" if key.endswith("ignored") else key)
    monkeypatch.setattr("sys.argv", ["app.py", "--headless"])
    args = MagicMock(headless=True, config=str(tmp_path / "custom.json"), port=9000, http_user="da_argomenti")
    with patch("settings.log.warning") as warning:
        yield tmp_path, args, lambda: [call.args[0] for call in warning.call_args_list]

def test_headless_file_wins_and_ignored_options_are_reported(headless_files, monkeypatch):
    path, args, warnings = headless_files
    (path / "custom.json").write_text('{"PORT": 1234}', encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["app.py", "--headless", "--http-user", "u", "--port=9000"])
    monkeypatch.setenv("HTTP_PASS", "segreta")

    settings.load_settings(args)

    assert settings.config == {"PORT": 1234}
    assert warnings() == ["log.settings.options_ignored --port, --http-user, HTTP_PASS"]

def test_headless_file_alone_has_no_warning(headless_files):
    path, args, warnings = headless_files
    (path / "custom.json").write_text('{"PORT": 1234}', encoding="utf-8")
    settings.load_settings(args)
    assert warnings() == []

def test_headless_missing_file_uses_default(headless_files):
    path, args, warnings = headless_files
    (path / "default.json").write_text('{"PORT": 5678}', encoding="utf-8")
    settings.load_settings(args)
    assert settings.config == {"PORT": 5678}
    assert warnings() == ["log.settings.config_not_found_default"]

def test_headless_no_files_uses_args(headless_files):
    path, args, warnings = headless_files
    settings.load_settings(args)
    assert settings.config["PORT"] == 9000
    assert settings.config["HTTP_USER"] == "da_argomenti"
    assert warnings() == ["log.settings.config_not_found_args"]

def test_headless_options_match_parser():
    """Ogni nuovo argomento va aggiunto anche a HEADLESS_OPTIONS."""
    import argparse
    from func.parse_args import parse_args

    with patch.object(argparse.ArgumentParser, "parse_args", autospec=True, side_effect=lambda parser: parser):
        parser = parse_args()

    options = {option for action in parser._actions for option in action.option_strings if option.startswith("--")}
    assert options - {"--help", "--version", "--open-settings", "--headless", "--config"} == set(settings.HEADLESS_OPTIONS)
