class DocumentMessage:
    """Messaggio troppo lungo per Telegram, da inviare come file in allegato."""

    def __init__(self, caption: str, filename: str, content: str):
        self.caption = caption
        self.filename = filename
        self.content = content

    def __str__(self):
        return f"{self.caption} [{self.filename}]"
