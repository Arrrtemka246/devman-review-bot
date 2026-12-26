"""Send operational logs through a separate Telegram bot."""

import logging
import sys


class TelegramLogsHandler(logging.Handler):
    def __init__(self, bot, chat_id, secrets=()):
        super().__init__(level=logging.INFO)
        self.bot = bot
        self.chat_id = chat_id
        self.secrets = tuple(secret for secret in secrets if secret)
        self.sending = False

    def emit(self, record):
        # Telegram may itself log during send_message. Handler's RLock makes
        # this guard safe for recursive logging and concurrent callers.
        if self.sending:
            return
        self.sending = True
        try:
            message = self.format(record)
            for secret in self.secrets:
                message = message.replace(secret, '[REDACTED]')
            # Telegram counts UTF-16 code units; keep room for astral symbols.
            for start in range(0, len(message), 1900):
                self.bot.send_message(
                    chat_id=self.chat_id, text=message[start:start + 1900],
                    parse_mode=None, disable_web_page_preview=True,
                )
        except Exception:
            # Logging must never stop the review bot or recursively log its
            # own delivery failure. Avoid printing token-bearing exceptions.
            sys.stderr.write('Telegram log delivery failed; see local service logs.\n')
        finally:
            self.sending = False
