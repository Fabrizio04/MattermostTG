import time

from model.DocumentMessage import DocumentMessage
from model.PendingMessage import PendingMessage

class FailedMessage:
    def __init__(self, notification_msg: str | DocumentMessage | PendingMessage):
        self.notification_msg = notification_msg
        self.attempts = 0
        self.created_at = time.time()