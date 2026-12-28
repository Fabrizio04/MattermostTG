from func.message import send_telegram
from model.DocumentMessage import DocumentMessage
from model.PendingMessage import PendingMessage
from unittest.mock import patch, MagicMock

def test_send_telegram_missing_credentials(monkeypatch):
    monkeypatch.setattr("func.message.config", {"TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": ""})
    
    result = send_telegram("Test message")
    assert result is None

@patch("func.message.requests.post")
def test_send_telegram_success(mock_post, monkeypatch):
    monkeypatch.setattr("func.message.config", {
        "TELEGRAM_BOT_TOKEN": "fake_token",
        "TELEGRAM_CHAT_ID": "fake_chat_id",
        "TG_HTTP_TIMEOUT": 5
    })
    
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_post.return_value = mock_response

    with patch("func.message.enqueue_failed_message") as mock_enqueue:
        result = send_telegram("Messaggio ok", is_retry=False)
        
        assert result is True
        mock_enqueue.assert_not_called()
        mock_post.assert_called_once_with(
            "https://api.telegram.org/botfake_token/sendMessage",
            json={"chat_id": "fake_chat_id", "text": "Messaggio ok", "parse_mode": "Markdown"},
            timeout=5
        )

@patch("func.message.requests.post")
def test_send_telegram_http_error_not_retry(mock_post, monkeypatch):
    monkeypatch.setattr("func.message.config", {
        "TELEGRAM_BOT_TOKEN": "fake_token",
        "TELEGRAM_CHAT_ID": "fake_chat_id"
    })
    
    mock_response = MagicMock()
    mock_response.status_code = 400
    mock_response.text = "Bad Request"
    mock_post.return_value = mock_response

    with patch("func.message.enqueue_failed_message") as mock_enqueue:
        result = send_telegram("Messaggio fallito", is_retry=False)
        
        assert result is False
        mock_enqueue.assert_called_once_with("Messaggio fallito")

@patch("func.message.requests.post")
def test_send_telegram_http_error_is_retry(mock_post, monkeypatch):
    monkeypatch.setattr("func.message.config", {
        "TELEGRAM_BOT_TOKEN": "fake_token",
        "TELEGRAM_CHAT_ID": "fake_chat_id"
    })
    
    mock_response = MagicMock()
    mock_response.status_code = 500
    mock_post.return_value = mock_response

    with patch("func.message.enqueue_failed_message") as mock_enqueue:
        result = send_telegram("Messaggio di retry fallito", is_retry=True)
        
        assert result is False
        mock_enqueue.assert_not_called()

@patch("func.message.requests.post")
def test_send_telegram_exception_enqueues(mock_post, monkeypatch):
    monkeypatch.setattr("func.message.config", {
        "TELEGRAM_BOT_TOKEN": "fake_token",
        "TELEGRAM_CHAT_ID": "fake_chat_id"
    })
    
    mock_post.side_effect = Exception("Connection error")

    with patch("func.message.enqueue_failed_message") as mock_enqueue:
        result = send_telegram("Messaggio in timeout", is_retry=False)
        
        assert result is False
        mock_enqueue.assert_called_once_with("Messaggio in timeout")

@patch("func.message.requests.post")
def test_send_telegram_invalid_markdown_sends_plain_text(mock_post, monkeypatch):
    monkeypatch.setattr("func.message.config", {
        "TELEGRAM_BOT_TOKEN": "fake_token",
        "TELEGRAM_CHAT_ID": "fake_chat_id"
    })

    invalid = MagicMock(status_code=400, text="Bad Request: can't parse entities: Can't find end of the entity")
    mock_post.side_effect = [invalid, MagicMock(status_code=200)]

    with patch("func.message.enqueue_failed_message") as mock_enqueue:
        assert send_telegram("*mario\\_rossi") is True

        mock_enqueue.assert_not_called()
        assert mock_post.call_count == 2
        assert mock_post.call_args.kwargs["json"] == {"chat_id": "fake_chat_id", "text": "*mario_rossi"}

@patch("func.message.requests.post")
def test_send_telegram_document(mock_post, monkeypatch):
    monkeypatch.setattr("func.message.config", {
        "TELEGRAM_BOT_TOKEN": "fake_token",
        "TELEGRAM_CHAT_ID": "fake_chat_id"
    })
    mock_post.return_value = MagicMock(status_code=200)

    assert send_telegram(DocumentMessage("didascalia", "messaggio.txt", "perché")) is True
    mock_post.assert_called_once_with(
        "https://api.telegram.org/botfake_token/sendDocument",
        data={"chat_id": "fake_chat_id", "caption": "didascalia", "parse_mode": "Markdown"},
        files={"document": ("messaggio.txt", "perché".encode("utf-8"), "text/plain")},
        timeout=5
    )

@patch("func.message.requests.post")
def test_send_telegram_document_failure_is_enqueued(mock_post, monkeypatch):
    monkeypatch.setattr("func.message.config", {
        "TELEGRAM_BOT_TOKEN": "fake_token",
        "TELEGRAM_CHAT_ID": "fake_chat_id"
    })
    mock_post.return_value = MagicMock(status_code=500, text="error")
    document = DocumentMessage("didascalia", "messaggio.txt", "testo")

    with patch("func.message.enqueue_failed_message") as mock_enqueue:
        assert send_telegram(document) is False
        mock_enqueue.assert_called_once_with(document)

@patch("func.message.requests.post")
def test_send_telegram_pending_is_only_enqueued(mock_post):
    pending = PendingMessage(1, "general", "Mario", "segreto")

    with patch("func.message.enqueue_failed_message") as mock_enqueue:
        assert send_telegram(pending) is False
        mock_enqueue.assert_called_once_with(pending)
        mock_post.assert_not_called()
