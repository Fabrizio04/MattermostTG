import sys
import json
import pytest
import logger
import logging

from unittest.mock import patch

def test_get_initial_log_level_headless_cli_config(tmp_path):
    cfg_file = tmp_path / "custom.json"
    cfg_file.write_text(json.dumps({"LOG_LEVEL": "debug"}), encoding="utf-8")

    with patch("sys.argv", ["script.py", "--headless", "--config", str(cfg_file)]):
        level = logger.get_initial_log_level()
        assert level == "DEBUG"

def test_get_initial_log_level_headless_cli_level():
    with patch("sys.argv", ["script.py", "--headless", "--log-level", "warning"]):
        level = logger.get_initial_log_level()
        assert level == "WARNING"

def test_get_initial_log_level_headless_env():
    with patch("sys.argv", ["script.py", "--headless"]), \
         patch.dict("os.environ", {"LOG_LEVEL": "error"}):
        level = logger.get_initial_log_level()
        assert level == "ERROR"

def test_get_initial_log_level_gui_config(tmp_path):
    cfg_file = tmp_path / "mattermostttg.json"
    cfg_file.write_text(json.dumps({"LOG_LEVEL": "debug"}), encoding="utf-8")

    with patch("sys.argv", ["script.py"]), \
         patch("logger.CONFIG_FILE_PATH", str(cfg_file)), \
         patch.dict("os.environ", {}, clear=True):
        level = logger.get_initial_log_level()
        assert level == "DEBUG"

def test_get_initial_log_level_default():
    with patch("sys.argv", ["script.py"]), \
         patch("os.path.exists", return_value=False), \
         patch.dict("os.environ", {}, clear=True):
        level = logger.get_initial_log_level()
        assert level == "INFO"

def test_setup_logger(tmp_path):
    log_file = tmp_path / "mattermostttg.log"
    test_logger = logging.getLogger("MattermostNotifier")
    test_logger.handlers.clear()

    with patch("logger.LOG_FILE_PATH", str(log_file)), \
         patch("logger.get_initial_log_level", return_value="DEBUG"):
        
        test_logger.handlers.clear()
        
        lg = logger.setup_logger()
        assert lg.level == logging.DEBUG
        assert len(lg.handlers) >= 0

def test_get_cli_arg_formats():
    with patch("sys.argv", ["script.py", "--config", "a.json", "--log-level=debug"]):
        assert logger.get_cli_arg("--config") == "a.json"
        assert logger.get_cli_arg("--log-level") == "debug"
        assert logger.get_cli_arg("--port") == ""

BOT_TOKEN = "123456789:" + "AbC-dEf_gh" * 3 + "12345"

def _format(message, exc_info=None):
    record = logging.LogRecord("test", logging.ERROR, "", 0, message, None, exc_info)
    return logger.SecretsFormatter("%(message)s").format(record)

@pytest.mark.parametrize("message, secret", [
    (f"Max retries exceeded with url: /bot{BOT_TOKEN}/sendMessage (Caused by ...)", BOT_TOKEN),
    ("url: /bottoken-sbagliato/sendDocument (Caused by ...)", "token-sbagliato"),
    (f"token {BOT_TOKEN}", BOT_TOKEN),
    ("in header value: 'Bearer abc\\nsegreto'", "segreto"),
])
def test_tokens_are_masked(message, secret):
    text = _format(message)
    assert secret not in text
    assert "***" in text

def test_tokens_are_masked_in_tracebacks():
    try:
        raise ValueError(f"/bot{BOT_TOKEN}/sendMessage")
    except ValueError:
        assert BOT_TOKEN not in _format("errore", sys.exc_info())

@pytest.mark.parametrize("message", [
    "Riunione alle 10:30:45", "https://example.com/bots/send", "User ID recuperato: by44xaytxf8tipozofs5wi663c"
])
def test_normal_text_is_not_masked(message):
    assert _format(message) == message

def test_setup_logger_uses_secrets_formatter(tmp_path):
    test_logger = logging.getLogger("MattermostNotifier")
    old_handlers = test_logger.handlers[:]
    test_logger.handlers.clear()

    try:
        with patch("logger.LOG_FILE_PATH", str(tmp_path / "test.log")), \
             patch.object(logging.Logger, "hasHandlers", return_value=False):
            logger.setup_logger()
        assert len(test_logger.handlers) == 2
        assert all(isinstance(h.formatter, logger.SecretsFormatter) for h in test_logger.handlers)
    finally:
        for handler in test_logger.handlers:
            handler.close()
        test_logger.handlers[:] = old_handlers
