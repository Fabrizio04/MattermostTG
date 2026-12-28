import re
import emoji

from func.aes import aes, AesKeyUnavailableError
from func.i18n import get
from func.markdown import escape_markdown, escape_message
from settings import config
from datetime import datetime
from model.DocumentMessage import DocumentMessage
from model.PendingMessage import PendingMessage

# Limiti di Telegram: 4096 caratteri per i messaggi, 1024 per le didascalie dei file
MAX_MESSAGE_LENGTH = 4096
PREVIEW_LENGTH = 500

# Una emoji non può essere attaccata a lettere o numeri: esclude orari (10:30:45), indirizzi MAC, IPv6, ecc.
_CUSTOM_EMOJI_REGEX = re.compile(r'(?<![a-zA-Z0-9]):([a-zA-Z0-9_+-]+):(?![a-zA-Z0-9])')

def _replace_custom_emoji(match):
    return f"[{match.group(1)}]"

def _length(text):
    """Lunghezza come la calcola Telegram (unità UTF-16: una emoji vale 2)."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2

def _truncate(text, limit):
    if _length(text) <= limit:
        return text
    cut = text.encode("utf-16-le", "surrogatepass")[:limit * 2].decode("utf-16-le", "ignore")
    return f"{cut.rstrip()}…"

def _build_message(date, channel, sender, message_text, use_escape):
    lines = ["🔔 *Mattermost Notifier*"]
    lines.append(f"📅 *{get('main.date')}:* {date.strftime(get('main.date_format'))}")

    if config.get("ANONYMOUS_MODE", False) or (not config.get("INCLUDE_CHANNEL", True) and not config.get("INCLUDE_SENDER", True) and not config.get("INCLUDE_MESSAGE", True)):
        lines.append(get("main.default_msg"))
    else:
        if config.get("INCLUDE_CHANNEL", True) and channel:
            lines.append(f"📢 *{get('main.channel')}:* {escape_markdown(channel) if use_escape else channel}")

        if config.get("INCLUDE_SENDER", True) and sender:
            lines.append(f"👤 *{get('main.sender')}:* {escape_markdown(sender) if use_escape else sender}")

        if config.get("INCLUDE_MESSAGE", True) and message_text:
            lines.append(f"💬 *{get('main.message')}:*\n{escape_message(message_text) if use_escape else message_text}")

    return "\n".join(lines)

def format_notification(create_at_ms, channel, sender, message_text):
    """
    Restituisce il testo da inviare, un DocumentMessage se supera il limite di Telegram,
    oppure un PendingMessage se la chiave AES non è leggibile.
    """

    date = datetime.fromtimestamp(create_at_ms / 1000.0) if create_at_ms else datetime.now()
    file_suffix = date.strftime("%Y%m%d_%H%M%S")
    original_text = message_text

    if message_text:
        message_text = emoji.emojize(message_text, language='alias')
        message_text = _CUSTOM_EMOJI_REGEX.sub(_replace_custom_emoji, message_text)

    # Con AES attivo il testo viene letto nel decrypter, quindi non serve l'escape
    plain_message = _build_message(date, channel, sender, message_text, False)

    if config.get("AES_ENCRYPTION_ENABLED", False):
        try:
            encrypted = aes(plain_message)
        except AesKeyUnavailableError:
            return PendingMessage(int(date.timestamp() * 1000), channel, sender, original_text)

        if _length(encrypted) <= MAX_MESSAGE_LENGTH:
            return encrypted

        return DocumentMessage(
            f"🔔 *Mattermost Notifier*\n🔐 {get('document.caption_encrypted')}",
            f"{get('document.filename_encrypted')}_{file_suffix}.txt",
            encrypted.strip("`")
        )

    if _length(plain_message) <= MAX_MESSAGE_LENGTH:
        return _build_message(date, channel, sender, message_text, True)

    preview = _build_message(date, channel, sender, _truncate(message_text, PREVIEW_LENGTH), True)

    return DocumentMessage(
        f"{preview}\n\n📎 {get('document.caption')}",
        f"{get('document.filename')}_{file_suffix}.txt",
        message_text
    )
