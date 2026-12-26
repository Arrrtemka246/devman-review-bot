import logging
import unittest
from unittest.mock import MagicMock, patch

from telegram_logging import TelegramLogsHandler


class TelegramLoggingTests(unittest.TestCase):
    def test_traceback_is_sent_and_secrets_are_redacted(self):
        bot = MagicMock()
        handler = TelegramLogsHandler(bot, 'admin', secrets=['secret-token'])
        logger = logging.Logger('monitor-test')
        logger.addHandler(handler)
        try:
            1 / 0
        except ZeroDivisionError:
            logger.exception('Failed: secret-token')
        message = bot.send_message.call_args.kwargs['text']
        self.assertIn('ZeroDivisionError', message)
        self.assertIn('[REDACTED]', message)
        self.assertNotIn('secret-token', message)

    def test_failure_does_not_break_application_and_handler_recovers(self):
        bot = MagicMock()
        bot.send_message.side_effect = [RuntimeError('offline'), None]
        handler = TelegramLogsHandler(bot, 'admin')
        logger = logging.Logger('monitor-test')
        logger.addHandler(handler)
        with patch('telegram_logging.sys.stderr'):
            logger.error('first')
        logger.error('second')
        self.assertEqual(bot.send_message.call_count, 2)

    def test_telegram_logging_during_delivery_does_not_recurse(self):
        bot = MagicMock()
        handler = TelegramLogsHandler(bot, 'admin')
        logger = logging.Logger('monitor-test')
        logger.addHandler(handler)
        bot.send_message.side_effect = lambda **kwargs: logger.error('network log')
        logger.error('original')
        bot.send_message.assert_called_once()


if __name__ == '__main__':
    unittest.main()
