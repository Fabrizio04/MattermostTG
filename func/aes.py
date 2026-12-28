import os
import sys
import base64
import keyring

from logger import log
from func.i18n import get
from settings import (
    APP_NAME, APP_DIR, config, settings_lock,
    read_sensitive_data, store_sensitive_value, open_private
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Modalità headless: file della chiave, con nome indipendente dalla lingua
AES_KEY_FILENAME = "mattermosttg.key"

# Nomi usati fino alla 1.0.6, tradotti nei language pack
LEGACY_KEY_FILENAMES = {"it_IT": "chiave_aes", "en_US": "aes_key"}

# Chiave headless che non è stato possibile scrivere su file: resta la stessa fino al riavvio
_session_key = None

class AesKeyUnavailableError(Exception):
    """La chiave AES potrebbe esistere, ma al momento non è leggibile o salvabile."""

def _read_key_file(key_path):
    if not os.path.exists(key_path):
        return ""
    try:
        with open(key_path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception as e:
        # Generare una chiave nuova sovrascriverebbe quella esistente
        raise AesKeyUnavailableError(f"{get('log.aes.error_fs_read')} {e}") from e

def _read_legacy_key():
    """Cerca la chiave delle versioni precedenti, partendo dalla lingua in uso."""
    names = [
        get("settings.aes.key.filename", ""),
        LEGACY_KEY_FILENAMES.get(config.get("LANGUAGE")),
        *LEGACY_KEY_FILENAMES.values()
    ]
    for name in names:
        key_hex = _read_key_file(os.path.join(APP_DIR, f"{name}.txt")) if name else ""
        if key_hex:
            return key_hex
    return ""

def _get_or_create_fs_key():
    global _session_key

    key_path = os.path.join(APP_DIR, AES_KEY_FILENAME)
    key_hex = _read_key_file(key_path) or _session_key

    if key_hex:
        return key_hex

    key_hex = _read_legacy_key() or os.urandom(32).hex()

    try:
        with open(key_path, "w", encoding="utf-8", opener=open_private) as f:
            f.write(key_hex)
        log.debug(get("log.aes.key_saved"))
    except Exception as e:
        log.error(f"{get('log.aes.error_fs_save')} {e}")
        _session_key = key_hex

    return key_hex

def create_aes_key():
    """Modalità GUI: genera una nuova chiave e la salva nel keyring o, se non disponibile, nel file di configurazione."""
    key_hex = os.urandom(32).hex()

    if not store_sensitive_value("AES_ENCRYPTION_KEY", key_hex):
        raise AesKeyUnavailableError(get("log.aes.error_key_unavailable"))

    return key_hex

def get_or_create_aes_key():
    """Restituisce la chiave AES, creandola solo se è certo che non esista.
    Se non è leggibile solleva AesKeyUnavailableError."""

    is_headless = "--headless" in sys.argv or os.getenv("HEADLESS", "false").lower() == "true"

    with settings_lock:
        if is_headless:
            return (config.get("AES_ENCRYPTION_KEY") or "").strip() or _get_or_create_fs_key()

        # La chiave è nel file solo se il keyring non l'ha accettata, quindi è la più recente
        key_hex = read_sensitive_data().get("AES_ENCRYPTION_KEY")
        if key_hex:
            return key_hex

        try:
            key_hex = keyring.get_password(APP_NAME, "AES_ENCRYPTION_KEY")
        except Exception as e:
            raise AesKeyUnavailableError(e) from e

        return key_hex or create_aes_key()

def aes(payload):

    if not config.get("AES_ENCRYPTION_ENABLED", False):
        return ""

    try:
        CHIAVE_HEX = get_or_create_aes_key()

        if not CHIAVE_HEX:
            raise Exception(get("log.aes.error_key_unavailable"))

        chiave = bytes.fromhex(CHIAVE_HEX)

        nonce = os.urandom(12)
        aesgcm = AESGCM(chiave)
        testo_cifrato = aesgcm.encrypt(nonce, payload.encode('utf-8'), None)

        pacchetto = nonce + testo_cifrato
        payload_base64 = base64.b64encode(pacchetto).decode('utf-8')

        return f"`{payload_base64}`"

    except AesKeyUnavailableError as e:
        log.warning(f"{get('log.aes.key_not_readable')} {e}")
        raise
    except Exception as e:
        log.error(f"{get('log.aes.error_execution')} {e}")
        return ""
