import os
import re
import sys
import json
import logging

from pathlib import Path

APP_DIR = Path.home() / ".mattermost_notifier"
try:
    APP_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    pass

LOG_FILE_PATH = os.path.join(APP_DIR, "mattermosttg.log")
CONFIG_FILE_PATH = os.path.join(APP_DIR, "mattermosttg.json")

def get_cli_arg(name):
    """Legge un argomento da riga di comando, sia come "--nome valore" sia come "--nome=valore"."""
    for idx, arg in enumerate(sys.argv):
        if arg == name and idx + 1 < len(sys.argv):
            return sys.argv[idx + 1]
        if arg.startswith(f"{name}="):
            return arg.split("=", 1)[1]
    return ""

def get_custom_config_path():
    """Percorso del file di configurazione custom (--config o ENV CONFIG_PATH)."""
    return get_cli_arg("--config") or os.getenv("CONFIG_PATH", "")

def find_config_file(custom_path, default_path):
    """File di configurazione da usare in modalità headless: quello indicato o, se non esiste, quello predefinito.
    Restituisce una stringa vuota se non è stato indicato o se non esiste nessuno dei due."""
    if custom_path:
        for path in (custom_path, default_path):
            if os.path.exists(path):
                return path
    return ""

def get_initial_log_level():
    """
    Determina il livello di log iniziale:
    - Se headless:
        1. Se è in uso un file di configurazione (--config o ENV CONFIG_PATH), vale solo quello.
        2. Altrimenti cerca --log-level da CLI.
        3. Se assente, cerca nella ENV (LOG_LEVEL).
    - Se non headless (GUI):
        - Legge direttamente dal file di configurazione standard JSON (CONFIG_FILE_PATH).
    - Fallback finale: "INFO".
    """

    is_headless = "--headless" in sys.argv or os.getenv("HEADLESS", "false").lower() == "true"

    if is_headless:
        config_file = find_config_file(get_custom_config_path(), CONFIG_FILE_PATH)

        if config_file:
            try:
                with open(config_file, "r", encoding="utf-8") as f:
                    return json.load(f).get("LOG_LEVEL", "INFO").upper()
            except Exception:
                return "INFO"

        cli_level = get_cli_arg("--log-level")
        if cli_level:
            return cli_level.upper()

        env_level = os.getenv("LOG_LEVEL", "")
        if env_level:
            return env_level.upper()
        
    else:
        if os.path.exists(CONFIG_FILE_PATH):
            try:
                with open(CONFIG_FILE_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get("LOG_LEVEL", "INFO").upper()
            except Exception:
                pass

    return "INFO"

# Token che possono comparire nei messaggi di errore delle librerie HTTP
SECRETS_REGEX = [
    (re.compile(r"/bot[^/\s]+/(sendMessage|sendDocument)"), r"/bot***/\1"),  # URL delle API di Telegram
    (re.compile(r"\b\d{6,}:[A-Za-z0-9_-]{30,}"), "***"),            # Token di un bot Telegram
    (re.compile(r"Bearer [^'\"\n]+"), "Bearer ***")                 # Token Mattermost negli header
]

class SecretsFormatter(logging.Formatter):
    """Maschera i token in tutto ciò che viene scritto nel log, comprese le eccezioni."""

    def format(self, record):
        text = super().format(record)
        for regex, replacement in SECRETS_REGEX:
            text = regex.sub(replacement, text)
        return text

def setup_logger():
    """
    Configura il logger per stampare a schermo e salvare su file.
    Livelli supportati: logging.DEBUG, logging.INFO, logging.WARNING, logging.ERROR
    """

    logger = logging.getLogger("MattermostNotifier")
    level_str = get_initial_log_level()
    
    level_map = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR
    }

    logger.setLevel(level_map.get(level_str, logging.INFO))

    if logger.hasHandlers():
        return logger

    formatter = SecretsFormatter(
        "[%(asctime)s] [%(levelname)s] %(message)s", 
        datefmt="%d/%m/%Y %H:%M:%S"
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    try:
        file_handler = logging.FileHandler(LOG_FILE_PATH, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except Exception as e:
        print(f"Impossibile creare il file di log: {e}")

    return logger

log = setup_logger()