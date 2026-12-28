import os
import re
import sys
import json
import keyring
import threading

from logger import log, get_custom_config_path, find_config_file
from pathlib import Path

from func.get_system_locale import get_system_locale

APP_NAME = "MattermostNotifier"

APP_DIR = Path.home() / ".mattermost_notifier"
try:
    APP_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    pass

CONFIG_FILE_PATH = os.path.join(APP_DIR, "mattermosttg.json")

config = {
    "MATTERMOST_WS_URL": "",
    "TELEGRAM_CHAT_ID": "",
    "EXCLUDED_SENDERS": "",
    "EXCLUDED_CHANNELS": "",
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
    "THEME": "light",
    "LANGUAGE": get_system_locale()
}

VALID_THEMES = {"light", "dark"}
URL_REGEX = re.compile(r"^wss?://[^\s/$.?#].[^\s]*$")
LANG_REGEX = re.compile(r"^[a-z]{2}_[A-Z]{2}$")
VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR"}
TOKEN_KEYS = ["MATTERMOST_TOKEN", "TELEGRAM_BOT_TOKEN"]
SENSITIVE_KEYS = TOKEN_KEYS + ["AES_ENCRYPTION_KEY"]
HEADLESS_KEYS = ["PORT","HTTP_USER","HTTP_PASS"]

# Argomenti e ENV che non valgono se è in uso un file di configurazione.
# LANGUAGE è esclusa: su Linux è spesso già impostata dal sistema.
HEADLESS_OPTIONS = {
    "--port": "PORT",
    "--http-user": "HTTP_USER",
    "--http-pass": "HTTP_PASS",
    "--ws-url": "MATTERMOST_WS_URL",
    "--token": "MATTERMOST_TOKEN",
    "--bot-token": "TELEGRAM_BOT_TOKEN",
    "--chat-id": "TELEGRAM_CHAT_ID",
    "--excluded-senders": "EXCLUDED_SENDERS",
    "--excluded-channels": "EXCLUDED_CHANNELS",
    "--echo-suppression": "ECHO_SUPPRESSION_ENABLED",
    "--anonymous-mode": "ANONYMOUS_MODE",
    "--include-sender": "INCLUDE_SENDER",
    "--include-channel": "INCLUDE_CHANNEL",
    "--include-message": "INCLUDE_MESSAGE",
    "--aes-enabled": "AES_ENCRYPTION_ENABLED",
    "--aes-key": "AES_ENCRYPTION_KEY",
    "--ws-val": "WS_RECONNECT_TIMEOUT",
    "--retry-val": "RETRY_LOGIC_TIMEOUT",
    "--attempts-val": "RETRY_LOGIC_MAX_ATTEMPTS",
    "--tg-http-val": "TG_HTTP_TIMEOUT",
    "--log-level": "LOG_LEVEL",
    "--lang": None
}

# Token che non è stato possibile leggere dal keyring (es. portachiavi ancora bloccato all'avvio)
_unread_tokens = set()

# GUI, listener e coda di retry girano in thread diversi: evita scritture sovrapposte
settings_lock = threading.RLock()

def _load(file_path):
    """Carica il file nella configurazione in memoria e ne restituisce il contenuto."""
    global config
    
    if os.path.exists(file_path):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                saved_data = json.load(f)
                config.update(saved_data)
                return saved_data
        except Exception as e:
            from func.i18n import get
            log.error(f"{get('log.settings.error_load')} {e}")

    return {}

def _get_provided_options():
    """Impostazioni passate da riga di comando o variabili d'ambiente."""
    provided = []
    for option, env in HEADLESS_OPTIONS.items():
        if any(arg == option or arg.startswith(f"{option}=") for arg in sys.argv[1:]):
            provided.append(option)
        elif env and os.getenv(env):
            provided.append(env)
    return provided

def _load_headless_file(custom_path):
    """Regola: o il file di configurazione, o gli argomenti/ENV, mai entrambi.
    Restituisce False se non c'è un file, quindi valgono gli argomenti/ENV."""
    from func.i18n import get

    config_file = find_config_file(custom_path, CONFIG_FILE_PATH)

    if custom_path and config_file != custom_path:
        fallback = "log.settings.config_not_found_default" if config_file else "log.settings.config_not_found_args"
        log.warning(get(fallback).format(path=custom_path, default=CONFIG_FILE_PATH))

    if not config_file:
        return False

    _load(config_file)

    ignored = _get_provided_options()
    if ignored:
        log.warning(get("log.settings.options_ignored").format(path=config_file, options=", ".join(ignored)))

    return True

def load_settings(args = None):
    global config

    if args and args.headless:
        if not _load_headless_file(args.config):
            config["MATTERMOST_WS_URL"] = args.ws_url
            config["MATTERMOST_TOKEN"] = args.token
            config["TELEGRAM_BOT_TOKEN"] = args.bot_token
            config["TELEGRAM_CHAT_ID"] = args.chat_id
            config["EXCLUDED_SENDERS"] = args.excluded_senders
            config["EXCLUDED_CHANNELS"] = args.excluded_channels
            config["ECHO_SUPPRESSION_ENABLED"] = args.echo_suppression
            config["ANONYMOUS_MODE"] = args.anonymous_mode
            config["INCLUDE_SENDER"] = args.include_sender
            config["INCLUDE_CHANNEL"] = args.include_channel
            config["INCLUDE_MESSAGE"] = args.include_message
            config["AES_ENCRYPTION_ENABLED"] = args.aes_enabled
            config["AES_ENCRYPTION_KEY"] = args.aes_key
            config["WS_RECONNECT_TIMEOUT"] = args.ws_val
            config["RETRY_LOGIC_TIMEOUT"] = args.retry_val
            config["RETRY_LOGIC_MAX_ATTEMPTS"] = args.attempts_val
            config["TG_HTTP_TIMEOUT"] = args.tg_http_val
            config["LOG_LEVEL"] = args.log_level
            config["LANGUAGE"] = args.lang
            config["PORT"] = args.port
            config["HTTP_USER"] = args.http_user
            config["HTTP_PASS"] = args.http_pass
    else:
        saved_data = _load(CONFIG_FILE_PATH)

        for key in TOKEN_KEYS:
            # Un token è nel file solo se il keyring non l'ha accettato, quindi è il valore più recente
            if saved_data.get(key):
                _unread_tokens.discard(key)
                continue
            try:
                config[key] = keyring.get_password(APP_NAME, key) or ""
                _unread_tokens.discard(key)
            except Exception as e:
                from func.i18n import get
                log.error(f"{get('log.settings.error_keyring')} {e}")
                config[key] = config.get(key) or ""
                if not config[key]:
                    _unread_tokens.add(key)

def read_sensitive_data():
    """Dati sensibili presenti in chiaro nel file (solo se il keyring non li ha accettati)."""
    try:
        with open(CONFIG_FILE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {key: data[key] for key in SENSITIVE_KEYS if data.get(key)}
    except Exception:
        return {}

def has_plaintext_sensitive_data():
    return bool(read_sensitive_data())

def _store_sensitive_data(data):
    """Sposta i dati sensibili nel keyring e restituisce i dati da scrivere nel file.
    Nel file restano solo i valori che il keyring non ha accettato, per non perderli."""
    remaining = dict(data)

    for key in SENSITIVE_KEYS:
        value = remaining.get(key)
        # Un valore vuoto solo perché il keyring non era leggibile non deve sovrascrivere quello salvato
        if value is None or (value == "" and key in _unread_tokens):
            remaining.pop(key, None)
            continue
        try:
            keyring.set_password(APP_NAME, key, value)
            # Alcuni backend (es. keyring disabilitato) non danno errore ma non salvano nulla
            if (keyring.get_password(APP_NAME, key) or "") != value:
                raise RuntimeError(key)
            del remaining[key]
        except Exception as e:
            from func.i18n import get
            log.error(f"{get('log.settings.error_save_keyring')} {e}")
            if value == "":
                del remaining[key]

    if any(key in remaining for key in SENSITIVE_KEYS):
        from func.i18n import get
        log.warning(get("log.settings.plaintext_sensitive_data"))

    return remaining

def validate_config(config_data: dict) -> bool:
    """Valida la struttura e i valori di un dizionario di configurazione.
    Restituisce True se tutto è valido altrimenti False.
    """

    # Verifica dict
    if not isinstance(config_data, dict):
        return False

    # Struttura json
    allowed_keys = set(config.keys()).union(set(SENSITIVE_KEYS + HEADLESS_KEYS))
    
    if not set(config_data.keys()).issubset(allowed_keys):
        return False

    try:
        # Stringhe
        str_keys = ["MATTERMOST_WS_URL", "EXCLUDED_SENDERS", "EXCLUDED_CHANNELS"] + SENSITIVE_KEYS
        for s_key in str_keys:
            val = config_data.get(s_key)
            if val is not None and not isinstance(val, str):
                return False

        # URL WebSocket (può essere vuoto o un URL ws:// / wss:// valido)
        ws_url = config_data.get("MATTERMOST_WS_URL", "")
        if ws_url and not URL_REGEX.match(ws_url):
            return False

        # Telegram Chat ID (stringhe/interi)
        if "TELEGRAM_CHAT_ID" in config_data:
            val = config_data.get("TELEGRAM_CHAT_ID")
            if val is not None and not isinstance(val, (str, int)):
                return False

        # Timeout e tentativi (interi positivi)
        for int_key in ["WS_RECONNECT_TIMEOUT", "RETRY_LOGIC_TIMEOUT", "RETRY_LOGIC_MAX_ATTEMPTS", "TG_HTTP_TIMEOUT"]:
            val = config_data.get(int_key)
            if val is not None and not isinstance(val, int):
                return False

        # Flag booleani
        bool_keys = [
            "ECHO_SUPPRESSION_ENABLED", "ANONYMOUS_MODE", "INCLUDE_SENDER",
            "INCLUDE_CHANNEL", "INCLUDE_MESSAGE", "AES_ENCRYPTION_ENABLED", "ALWAYS_ON_TOP"
        ]
        for b_key in bool_keys:
            val = config_data.get(b_key)
            if val is not None and not isinstance(val, bool):
                return False

        # Log Level
        log_level = config_data.get("LOG_LEVEL")
        if log_level is not None and log_level not in VALID_LOG_LEVELS:
            return False

        # Tema
        theme = config_data.get("THEME")
        if theme is not None and theme not in VALID_THEMES:
            return False

        # Lingua (Controllo formato esatto es. it_IT)
        language = config_data.get("LANGUAGE")
        if language is not None and (not isinstance(language, str) or not LANG_REGEX.match(language)):
            return False

        # Ccontrollo srv headless
        for h_key in HEADLESS_KEYS:
            val = config_data.get(h_key)
            if val is not None and not isinstance(val, (str, int)):
                return False

    except Exception as e:
        from func.i18n import get
        log.error(f"{get('log.settings.error_validate_config')} {e}")
        return False

    return True

def reset_settings():
    global config
    config["MATTERMOST_WS_URL"] = ""
    config["TELEGRAM_CHAT_ID"] = ""
    config["MATTERMOST_TOKEN"] = ""
    config["TELEGRAM_BOT_TOKEN"] = ""
    config["EXCLUDED_SENDERS"] = ""
    config["EXCLUDED_CHANNELS"] = ""
    config["ECHO_SUPPRESSION_ENABLED"] = True
    config["ANONYMOUS_MODE"] = False
    config["INCLUDE_SENDER"] = True
    config["INCLUDE_CHANNEL"] = True
    config["INCLUDE_MESSAGE"] = True
    config["AES_ENCRYPTION_ENABLED"] = False
    config["ALWAYS_ON_TOP"] = False
    config["WS_RECONNECT_TIMEOUT"] = 5
    config["RETRY_LOGIC_TIMEOUT"] = 10
    config["RETRY_LOGIC_MAX_ATTEMPTS"] = 5
    config["TG_HTTP_TIMEOUT"] = 5
    config["LOG_LEVEL"] = "INFO"
    import logging
    log.setLevel(logging.INFO)
    config["THEME"] = "light"
    config["LANGUAGE"] = get_system_locale()

def _merge_config(new_config_data, settings_path):
    """Unisce i nuovi valori a quelli già presenti nel file, per non perdere le chiavi non inviate.
    Se il file non è leggibile parte dalla configurazione in memoria."""
    try:
        with open(settings_path, "r", encoding="utf-8") as f:
            current_data = json.load(f)
        if not isinstance(current_data, dict):
            raise ValueError(settings_path)
    except Exception as e:
        from func.i18n import get
        log.error(f"{get('log.settings.error_load')} {e}")
        current_data = config

    return {**current_data, **new_config_data}

def save_settings_headless(new_config_data):
    """Salva i valori ricevuti sul file di configurazione, se l'app ne usa uno.
    Restituisce:
        - "file" se il salvataggio è riuscito
        - "memory" se non c'è un file (es. Docker con variabili d'ambiente)
        - "error" se il file c'è ma la scrittura è fallita
    """
    path = find_config_file(get_custom_config_path(), CONFIG_FILE_PATH)

    if not path:
        return "memory"

    return "file" if _save(_merge_config(new_config_data, path), path) else "error"

def save_settings(new_config_data):
    # I dati sensibili rimasti nel file e non presenti nei nuovi dati vanno conservati
    with settings_lock:
        data = {**read_sensitive_data(), **new_config_data}
        saved = _save(_store_sensitive_data(data), CONFIG_FILE_PATH, private=True)
        load_settings()
        return saved

def store_sensitive_value(key, value):
    """Salva un singolo dato sensibile nel keyring o, se non disponibile, nel file di configurazione."""
    with settings_lock:
        data = {key: value}
        file_exists = os.path.exists(CONFIG_FILE_PATH)
        if file_exists:
            data = _merge_config(data, CONFIG_FILE_PATH)

        remaining = _store_sensitive_data(data)
        if not remaining and not file_exists:
            return True
        return _save(remaining, CONFIG_FILE_PATH, private=True)

def open_private(path, flags):
    """Apre il file rendendolo accessibile solo all'utente corrente (Linux e macOS)."""
    fd = os.open(path, flags, 0o600)
    if os.name == "posix":
        try:
            os.fchmod(fd, 0o600)
        except OSError:
            pass
    return fd

def _save(new_config_data, settings_path, private=False):
    try:
        with open(settings_path, "w", encoding="utf-8", opener=open_private if private else None) as f:
            json.dump(new_config_data, f, indent=4)
        from func.i18n import get
        log.debug(get("log.settings.saved"))
        return True
    except Exception as e:
        from func.i18n import get
        log.error(f"{get('log.settings.error_save_settings')} {e}")
        return False
