import json
from unittest.mock import mock_open
from unittest.mock import MagicMock, patch
from HeadlessHTTPServer import HeadlessHTTPServer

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

def test_do_put_config_valid():
    handler = create_handler()
    handler.path = "/config"
    handler._check_auth = MagicMock(return_value=True)
    handler._send_json = MagicMock()

    payload = json.dumps({"THEME": "dark"}).encode("utf-8")
    handler.headers.get.return_value = str(len(payload))
    handler.rfile.read.return_value = payload

    with patch("HeadlessHTTPServer.validate_config", return_value=True) as mock_validate, \
         patch("HeadlessHTTPServer.save_settings_headless") as mock_save_headless, \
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
    assert args[0]["status"] == "success"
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