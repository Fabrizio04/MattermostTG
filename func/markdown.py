import re

# Parti già valide per Telegram, da lasciare intatte: blocchi di codice, codice inline e link.
# Se precedute da "\" non vengono considerate, perché Telegram leggerebbe il primo carattere come escape.
_KEEP_REGEX = re.compile(
    r"(?<!\\)(?:"
    r"```(?=[^`]*[^`\s]).+?```"
    r"|`[^`\n]*[^`\s][^`\n]*`"
    r"|\[[^\[\]\n]+\]\(https?://[^\s()]+\)"
    r")",
    re.DOTALL
)

def escape_markdown(text: str) -> str:
    """Esegue l'escape dei caratteri speciali del Markdown (legacy) di Telegram."""
    return re.sub(r"([_*`\[])", r"\\\1", text)

def unescape_markdown(text: str) -> str:
    """Rimuove l'escape, per l'invio come testo semplice."""
    return re.sub(r"\\([_*`\[])", r"\1", text)

def escape_message(text: str) -> str:
    """Come escape_markdown, ma conserva codice e link."""
    result = []
    pos = 0

    for match in _KEEP_REGEX.finditer(text):
        result.append(escape_markdown(text[pos:match.start()]))
        result.append(match.group(0))
        pos = match.end()

    result.append(escape_markdown(text[pos:]))
    return "".join(result)
