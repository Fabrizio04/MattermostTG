import pytest
import json
from unittest.mock import mock_open
from unittest.mock import MagicMock, patch
from HeadlessHTTPServer import HeadlessHTTPServer, get_visible_config

class MockSocket:
    def makefile(self, *args, **kwargs):
        return MagicMock()

def create_handler():
    handler = HeadlessHTTPServer.__new__(HeadlessHTTPServer)
    handler.request = MockSocket()
    handler.client_address = ("127.0.0.1", 12345)
    handler.server = MagicMock()
    handler.headers = MagicMock()
    handler.wfile = MagicMock()
    handler.rfile = MagicMock()
    return handler

def test_check_auth_no_creds():
    handler = create_handler()
    with patch("HeadlessHTTPServer.config") as mock_config:
        mock_config.get.return_value = ""
        assert handler._check_auth() is True

def test_check_auth_valid():
    handler = create_handler()
    handler.headers.get.return_value = "Basic dXNlcjpwYXNz"
    with patch("HeadlessHTTPServer.config") as mock_config:
        mock_config.get.side_effect = lambda key, default="": "user" if key == "HTTP_USER" else "pass"
        assert handler._check_auth() is True

def test_check_auth_invalid():
    handler = create_handler()
    handler.headers.get.return_value = "Basic d3Jvbmc="
    with patch("HeadlessHTTPServer.config") as mock_config:
        mock_config.get.side_effect = lambda key, default="": "user" if key == "HTTP_USER" else "pass"
        assert handler._check_auth() is False

def test_send_json():
    handler = create_handler()
    handler.send_response = MagicMock()
    handler.send_header = MagicMock()
    handler.end_headers = MagicMock()
    
    handler._send_json({"status": "ok"}, status=200)
    handler.send_response.assert_called_once_with(200)
    handler.wfile.write.assert_called_once()

def test_send_unauthorized():
    handler = create_handler()
    handler.send_response = MagicMock()
    handler.send_header = MagicMock()
    handler.end_headers = MagicMock()
    
    handler._send_unauthorized()
    handler.send_response.assert_called_once_with(401)
    handler.wfile.write.assert_called_once()

def test_do_get_public_path():
    handler = create_handler()
    handler.path = "/"
    handler._check_auth = MagicMock(return_value=True)
    
    with patch("HeadlessHTTPServer.resource_path", return_value="dummy_path"), \
         patch("builtins.open", mock_open(read_data="<html>doc</html>")):
        handler.send_response = MagicMock()
        handler.send_header = MagicMock()
        handler.end_headers = MagicMock()
        
        handler.do_GET()
        handler.send_response.assert_called_with(200)

@pytest.mark.parametrize("result, saved, message", [
    ("file", True, "settings.save.message"),
    ("memory", False, "settings.save.message_memory"),
    ("error", False, "settings.save.message_file_error"),
])
def test_do_put_config_valid(result, saved, message):
    handler = create_handler()
    handler.path = "/config"
    handler._check_auth = MagicMock(return_value=True)
    handler._send_json = MagicMock()

    payload = json.dumps({"THEME": "dark"}).encode("utf-8")
    handler.headers.get.return_value = str(len(payload))
    handler.rfile.read.return_value = payload

    with patch("HeadlessHTTPServer.validate_config", return_value=True) as mock_validate, \
         patch("HeadlessHTTPServer.save_settings_headless", return_value=result) as mock_save_headless, \
         patch("HeadlessHTTPServer.config") as mock_config, \
         patch("HeadlessHTTPServer.mattermost_listener.reconnect_websocket") as mock_reconnect, \
         patch("HeadlessHTTPServer.load_language") as mock_load_lang, \
         patch("HeadlessHTTPServer.get", side_effect=lambda k, *a, **kw: k):
        handler.do_PUT()

    mock_validate.assert_called_once_with({"THEME": "dark"})
    mock_save_headless.assert_called_once_with({"THEME": "dark"})
    mock_config.update.assert_called_once_with({"THEME": "dark"})
    mock_reconnect.assert_called_once()
    mock_load_lang.assert_called_once()
    handler._send_json.assert_called_once()
    args, kwargs = handler._send_json.call_args
    assert args[0] == {"status": "success", "saved_to_file": saved, "message": message}
    assert kwargs.get("status", 200) == 200

def test_do_put_config_invalid():
    handler = create_handler()
    handler.path = "/config"
    handler._check_auth = MagicMock(return_value=True)
    handler._send_json = MagicMock()

    payload = json.dumps({"THEME": "neon"}).encode("utf-8")
    handler.headers.get.return_value = str(len(payload))
    handler.rfile.read.return_value = payload

    with patch("HeadlessHTTPServer.validate_config", return_value=False), \
         patch("HeadlessHTTPServer.save_settings_headless") as mock_save_headless, \
         patch("HeadlessHTTPServer.get", side_effect=lambda k, *a, **kw: k):
        handler.do_PUT()

    mock_save_headless.assert_not_called()
    handler._send_json.assert_called_once()
    args, kwargs = handler._send_json.call_args
    assert args[0]["status"] == "error"
    assert kwargs.get("status") == 400

SECRETS = {"MATTERMOST_TOKEN": "mm", "TELEGRAM_BOT_TOKEN": "tg", "AES_ENCRYPTION_KEY": "k",
           "MATTERMOST_WS_URL": "wss://ok.it", "TELEGRAM_CHAT_ID": "1", "THEME": "light"}
CREDENTIALS = {"HTTP_USER": "u", "HTTP_PASS": "p"}

def _put(payload, current):
    handler = create_handler()
    handler.path = "/config"
    handler._check_auth = MagicMock(return_value=True)
    handler._send_json = MagicMock()
    body = json.dumps(payload).encode("utf-8")
    handler.headers.get.return_value = str(len(body))
    handler.rfile.read.return_value = body

    with patch("HeadlessHTTPServer.config", current), \
         patch("HeadlessHTTPServer.save_settings_headless", return_value="memory") as save, \
         patch("HeadlessHTTPServer.mattermost_listener.reconnect_websocket"), \
         patch("HeadlessHTTPServer.load_language"), \
         patch("HeadlessHTTPServer.get", side_effect=lambda k, *a: k):
        handler.do_PUT()

    args, kwargs = handler._send_json.call_args
    return args[0], kwargs.get("status", 200), save

def test_config_is_masked_only_without_credentials():
    with patch("HeadlessHTTPServer.config", dict(SECRETS)):
        visible = get_visible_config()
    assert visible == {**SECRETS, "MATTERMOST_TOKEN": "***", "TELEGRAM_BOT_TOKEN": "***", "AES_ENCRYPTION_KEY": "***"}

    # Una sola credenziale non basta ad attivare l'autenticazione, ma non va mostrata
    with patch("HeadlessHTTPServer.config", {"HTTP_USER": "", "HTTP_PASS": "p"}):
        assert get_visible_config() == {"HTTP_USER": "", "HTTP_PASS": "***"}

    with patch("HeadlessHTTPServer.config", {**SECRETS, **CREDENTIALS}):
        assert get_visible_config() == {**SECRETS, **CREDENTIALS}

@pytest.mark.parametrize("key, value", [
    ("MATTERMOST_TOKEN", "x"), ("TELEGRAM_BOT_TOKEN", "x"), ("AES_ENCRYPTION_KEY", "x"),
    ("HTTP_USER", "x"), ("HTTP_PASS", "x"), ("MATTERMOST_WS_URL", "wss://evil.it"),
    ("TELEGRAM_CHAT_ID", "2"), ("AES_ENCRYPTION_ENABLED", True)
])
def test_put_protected_value_needs_credentials(key, value):
    current = dict(SECRETS)
    response, status, save = _put({key: value}, current)
    assert status == 403
    assert response["rejected_keys"] == [key]
    assert current == SECRETS
    save.assert_not_called()

    current = {**SECRETS, **CREDENTIALS}
    response, status, save = _put({key: value}, current)
    assert status == 200
    assert current[key] == value

def test_put_partial_rejection():
    current = dict(SECRETS)
    response, status, save = _put({"THEME": "dark", "MATTERMOST_TOKEN": "x"}, current)
    assert status == 200
    assert response["rejected_keys"] == ["MATTERMOST_TOKEN"]
    assert current == {**SECRETS, "THEME": "dark"}
    save.assert_called_once_with({"THEME": "dark"})

@pytest.mark.parametrize("credentials", [{}, CREDENTIALS])
def test_put_masked_config_keeps_real_values(credentials):
    """GET mascherata, modifica di un valore e PUT di tutta la configurazione."""
    current = {**SECRETS, **credentials}
    payload = {**SECRETS, "MATTERMOST_TOKEN": "***", "TELEGRAM_BOT_TOKEN": "***", "AES_ENCRYPTION_KEY": "***", "THEME": "dark"}
    response, status, _ = _put(payload, current)
    assert status == 200
    assert "rejected_keys" not in response
    assert current == {**SECRETS, **credentials, "THEME": "dark"}
