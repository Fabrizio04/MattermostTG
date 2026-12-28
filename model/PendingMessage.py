class PendingMessage:
    """Messaggio in attesa di essere cifrato, perché la chiave AES non è leggibile.
    Contiene il testo in chiaro: resta solo in memoria e non va mai scritto nel log."""

    def __init__(self, create_at_ms: int, channel: str, sender: str, message_text: str):
        self.create_at_ms = create_at_ms
        self.channel = channel
        self.sender = sender
        self.message_text = message_text

    def __str__(self):
        return "[PendingMessage]"
