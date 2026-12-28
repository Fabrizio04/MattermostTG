import requests

from logger import log
from settings import config
from func.message_queue import enqueue_failed_message
from func.i18n import get
from func.markdown import unescape_markdown
from model.DocumentMessage import DocumentMessage
from model.PendingMessage import PendingMessage

def _post(bot_token, chat_id, message, use_markdown=True):
    timeout = int(config.get("TG_HTTP_TIMEOUT", 5))
    base_url = f"https://api.telegram.org/bot{bot_token}"
    is_document = isinstance(message, DocumentMessage)

    text = message.caption if is_document else message
    payload = {
        "chat_id": chat_id,
        "caption" if is_document else "text": text if use_markdown else unescape_markdown(text)
    }
    if use_markdown:
        payload["parse_mode"] = "Markdown"

    if is_document:
        files = {"document": (message.filename, message.content.encode("utf-8"), "text/plain")}
        return requests.post(f"{base_url}/sendDocument", data=payload, files=files, timeout=timeout)

    return requests.post(f"{base_url}/sendMessage", json=payload, timeout=timeout)

def send_telegram(message: str | DocumentMessage | PendingMessage, is_retry: bool = False) -> bool:
    """
    Invia un messaggio (testo o file in allegato) a Telegram.
    Restituisce True se ha successo altrimenti False.
    """

    # Non ancora cifrato: se ne occupa la coda, quando la chiave AES torna leggibile
    if isinstance(message, PendingMessage):
        enqueue_failed_message(message)
        return False

    bot_token = config.get("TELEGRAM_BOT_TOKEN")
    chat_id = config.get("TELEGRAM_CHAT_ID")

    if not bot_token or not chat_id:
        log.error(get("log.message.missing_tk_id"))
        return
    
    try:
        response = _post(bot_token, chat_id, message)

        # Markdown non valido: ritentare lo stesso testo fallirebbe sempre, quindi si invia come testo semplice
        if response.status_code == 400 and "can't parse entities" in response.text.lower():
            log.warning(get("log.message.markdown_fallback"))
            response = _post(bot_token, chat_id, message, use_markdown=False)

        if response.status_code == 200:
            log.info(get("log.message.notify_sent"))
            return True
        else:
            log.error(f"{get('log.message.http_error')} {response.status_code}: {response.text}")
        
    except Exception as e:
        log.error(f"{get('log.message.error')} {e}")

    if not is_retry:
        enqueue_failed_message(message)

    return False