import pytest
from unittest.mock import patch
from func.format_notification import format_notification, _length
from model.DocumentMessage import DocumentMessage
from model.PendingMessage import PendingMessage
from func.aes import AesKeyUnavailableError

def test_format_notification_standard(monkeypatch):
    monkeypatch.setattr("func.format_notification.config", {
        "ANONYMOUS_MODE": False,
        "INCLUDE_CHANNEL": True,
        "INCLUDE_SENDER": True,
        "INCLUDE_MESSAGE": True,
        "AES_ENCRYPTION_ENABLED": False
    })
    
    def mock_get(key_path, default=None):
        mapping = {
            "main.date_format": "%Y-%m-%d %H:%M:%S",
            "main.date": "Data",
            "main.channel": "Canale",
            "main.sender": "Mittente",
            "main.message": "Messaggio"
        }
        return mapping.get(key_path, key_path)

    monkeypatch.setattr("func.format_notification.get", mock_get)
    
    res = format_notification(1600000000000, "general", "Mario", "Ciao a tutti")
    
    assert "Mattermost Notifier" in res
    assert "Data:* 2020-09-13" in res
    assert "Canale:* general" in res
    assert "Mittente:* Mario" in res
    assert "Messaggio:*\nCiao a tutti" in res

def test_format_notification_anonymous_mode(monkeypatch):
    monkeypatch.setattr("func.format_notification.config", {
        "ANONYMOUS_MODE": True,
        "AES_ENCRYPTION_ENABLED": False
    })
    
    def mock_get(key_path, default=None):
        mapping = {
            "main.date_format": "%Y-%m-%d",
            "main.date": "Data",
            "main.default_msg": "Messaggio privato standard"
        }
        return mapping.get(key_path, key_path)

    monkeypatch.setattr("func.format_notification.get", mock_get)
    
    res = format_notification(1600000000000, "general", "Mario", "Segreto")

    assert "Data:* 2020-09-13" in res
    assert "Messaggio privato standard" in res
    assert "general" not in res
    assert "Mario" not in res
    assert "Segreto" not in res

@patch("func.format_notification.aes")
def test_format_notification_with_aes_encryption(mock_aes, monkeypatch):
    monkeypatch.setattr("func.format_notification.config", {
        "ANONYMOUS_MODE": False,
        "INCLUDE_CHANNEL": False,
        "INCLUDE_SENDER": False,
        "INCLUDE_MESSAGE": True,
        "AES_ENCRYPTION_ENABLED": True
    })
    
    def mock_get(key_path, default=None):
        return "%Y-%m-%d"
        
    monkeypatch.setattr("func.format_notification.get", mock_get)
    mock_aes.return_value = "CIPHERTEXT_ABC123"
    
    res = format_notification(None, "general", "Mario", "Messaggio da cifrare")
    
    mock_aes.assert_called_once()
    assert res == "CIPHERTEXT_ABC123"

def test_format_notification_with_emojis(monkeypatch):
    monkeypatch.setattr("func.format_notification.config", {
        "ANONYMOUS_MODE": False,
        "INCLUDE_CHANNEL": False,
        "INCLUDE_SENDER": False,
        "INCLUDE_MESSAGE": True,
        "AES_ENCRYPTION_ENABLED": False
    })

    def mock_get(key_path, default=None):
        mapping = {
            "main.date_format": "%Y-%m-%d",
            "main.date": "Data",
            "main.message": "Messaggio"
        }
        return mapping.get(key_path, key_path)

    monkeypatch.setattr("func.format_notification.get", mock_get)
    res = format_notification(1600000000000, "general", "Mario", "Ciao :smile: e :test:")

    assert "😄" in res
    assert "\\[test]" in res

def _format(monkeypatch, aes_enabled, *args):
    monkeypatch.setattr("func.format_notification.config", {"AES_ENCRYPTION_ENABLED": aes_enabled})
    monkeypatch.setattr("func.format_notification.get", lambda key: "label")
    monkeypatch.setattr("func.format_notification.aes", lambda text: text)
    return format_notification(None, *args)

def test_format_notification_escapes_markdown(monkeypatch):
    res = _format(monkeypatch, False, "dev_team", "@mario_rossi", "my_var e `other_var`")

    assert "dev\\_team" in res
    assert "@mario\\_rossi" in res
    assert "my\\_var e `other_var`" in res

def test_format_notification_no_escape_with_aes(monkeypatch):
    res = _format(monkeypatch, True, "dev_team", "@mario_rossi", "my_var")

    assert "\\" not in res

@pytest.mark.parametrize("text", [
    "riunione 10:30:45", "10:30:45", "alle 10:30: inizio", "10:30:45,123",
    "2026-12-24T10:30:45Z", "00:1a:2b:3c:4d:5e", "fe80::1:2:3"
])
def test_format_notification_keeps_times_and_addresses(monkeypatch, text):
    assert _format(monkeypatch, True, "general", "Mario", text).endswith("\n" + text)

def test_format_notification_custom_emojis_next_to_each_other(monkeypatch):
    res = _format(monkeypatch, True, "general", "Mario", "(:logo_a::logo_b:) :party: 10:30:45")

    assert res.endswith("([logo_a][logo_b]) [party] 10:30:45")

def test_format_notification_long_message_becomes_document(monkeypatch):
    text = "my_var 😄 " * 1000
    res = _format(monkeypatch, False, "dev_team", "@mario_rossi", text)

    assert isinstance(res, DocumentMessage)
    assert res.content == text
    assert res.filename.endswith(".txt")
    assert "@mario\\_rossi" in res.caption
    assert "my\\_var" in res.caption
    assert _length(res.caption.replace("\\", "")) <= 1024

def test_format_notification_limit(monkeypatch):
    header = len(_format(monkeypatch, True, "general", "Mario", "x").encode("utf-16-le")) // 2 - 1

    assert isinstance(_format(monkeypatch, False, "general", "Mario", "x" * (4096 - header)), str)
    assert isinstance(_format(monkeypatch, False, "general", "Mario", "x" * (4097 - header)), DocumentMessage)
    # Le emoji valgono 2 caratteri per Telegram
    assert isinstance(_format(monkeypatch, False, "general", "Mario", "😄" * 2048), DocumentMessage)

def test_format_notification_long_message_with_aes(monkeypatch):
    monkeypatch.setattr("func.format_notification.config", {"AES_ENCRYPTION_ENABLED": True})
    monkeypatch.setattr("func.format_notification.get", lambda key: "label")
    monkeypatch.setattr("func.format_notification.aes", lambda text: f"`{'A' * 5000}`")
    res = format_notification(None, "general", "Mario", "segreto " * 1000)

    assert isinstance(res, DocumentMessage)
    assert res.content == "A" * 5000
    assert "segreto" not in res.caption
    assert "Mario" not in res.caption

def test_format_notification_pending_without_key(monkeypatch):
    def no_key(text):
        raise AesKeyUnavailableError()

    monkeypatch.setattr("func.format_notification.config", {"AES_ENCRYPTION_ENABLED": True})
    monkeypatch.setattr("func.format_notification.get", lambda key: "label")
    monkeypatch.setattr("func.format_notification.aes", no_key)
    res = format_notification(1600000000000, "general", "Mario", "segreto :smile:")

    assert isinstance(res, PendingMessage)
    assert (res.create_at_ms, res.channel, res.sender, res.message_text) == (1600000000000, "general", "Mario", "segreto :smile:")
    # Il testo in chiaro non deve finire nel log
    assert "segreto" not in str(res)
