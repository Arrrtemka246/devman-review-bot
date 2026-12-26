import unittest
from unittest.mock import MagicMock, call, patch

import requests
from telegram.error import BadRequest, NetworkError, RetryAfter

from bot import fetch_reviews, format_review, notify_reviews, watch_reviews


class ReviewBotTests(unittest.TestCase):
    def test_review_results_and_links(self):
        attempt = {'lesson_title': 'Учебный урок', 'is_negative': True, 'lesson_url': 'https://dvmn.org/example/'}
        self.assertIn('нашлись ошибки', format_review(attempt))
        self.assertIn(attempt['lesson_url'], format_review(attempt))
        attempt.update(is_negative=False)
        self.assertIn('всё понравилось', format_review(attempt))
        del attempt['lesson_url']
        self.assertNotIn('None', format_review(attempt))

    def test_request_uses_timestamp_and_long_timeout(self):
        session = MagicMock()
        session.get.return_value.json.return_value = {'status': 'timeout', 'timestamp_to_request': 12}
        self.assertEqual(fetch_reviews(session, 11.5, 100)['timestamp_to_request'], 12)
        self.assertEqual(session.get.call_args.kwargs['params'], {'timestamp': 11.5})
        self.assertEqual(session.get.call_args.kwargs['timeout'], (10, 100))
        session.get.return_value.raise_for_status.assert_called_once()

    @patch('bot.time.sleep')
    def test_invalid_telegram_destination_is_not_retried(self, sleep):
        bot = MagicMock()
        bot.send_message.side_effect = BadRequest('Chat not found')
        with self.assertRaises(BadRequest):
            notify_reviews(bot, 'invalid', [{'lesson_title': 'Lesson', 'is_negative': False}], 5)
        bot.send_message.assert_called_once()
        sleep.assert_not_called()

    @patch('bot.time.sleep')
    @patch('bot.time.time', return_value=100)
    def test_network_errors_preserve_cursor_and_server_timeouts_advance_it(self, clock, sleep):
        attempt = {'lesson_title': 'Lesson', 'is_negative': False}
        responses = [requests.exceptions.ReadTimeout(), requests.exceptions.ConnectionError(),
                     {'status': 'timeout', 'timestamp_to_request': 105},
                     {'status': 'found', 'new_attempts': [attempt, attempt], 'last_attempt_timestamp': 120},
                     KeyboardInterrupt()]
        bot = MagicMock()
        with patch('bot.fetch_reviews', side_effect=responses) as fetch:
            with self.assertRaises(KeyboardInterrupt):
                watch_reviews(MagicMock(), bot, 'chat')
        self.assertEqual([args.args[1] for args in fetch.call_args_list], [100, 100, 100, 105, 120])
        self.assertEqual(bot.send_message.call_count, 2)
        sleep.assert_called_once_with(5)

    @patch('bot.time.sleep')
    def test_telegram_retries_do_not_skip_or_repeat_successful_messages(self, sleep):
        bot = MagicMock()
        bot.send_message.side_effect = [NetworkError('offline'), RetryAfter(2), None, None]
        attempts = [{'lesson_title': title, 'is_negative': False} for title in ['First', 'Second']]
        notify_reviews(bot, 'chat', attempts, 5)
        titles = [c.kwargs['text'] for c in bot.send_message.call_args_list]
        self.assertEqual(titles[0:3], [format_review(attempts[0])] * 3)
        self.assertEqual(titles[3], format_review(attempts[1]))
        self.assertEqual(sleep.call_args_list, [call(5), call(2)])

    @patch('bot.time.sleep')
    @patch('bot.time.time', return_value=100)
    def test_unexpected_error_is_logged_and_processing_resumes(self, clock, sleep):
        responses = [ZeroDivisionError('test failure'),
                     {'status': 'timeout', 'timestamp_to_request': 105},
                     KeyboardInterrupt()]
        with patch('bot.fetch_reviews', side_effect=responses) as fetch:
            with self.assertLogs('bot', level='ERROR') as logs:
                with self.assertRaises(KeyboardInterrupt):
                    watch_reviews(MagicMock(), MagicMock(), 'chat')
        self.assertIn('ZeroDivisionError', logs.output[0])
        self.assertEqual([c.args[1] for c in fetch.call_args_list], [100, 100, 105])
        sleep.assert_called_once_with(5)

    @patch('bot.time.sleep')
    @patch('bot.time.time', return_value=100)
    def test_invalid_response_does_not_advance_cursor(self, clock, sleep):
        responses = [{'status': 'unexpected'}, {'status': 'found'}, KeyboardInterrupt()]
        with patch('bot.fetch_reviews', side_effect=responses) as fetch:
            with self.assertRaises(KeyboardInterrupt):
                watch_reviews(MagicMock(), MagicMock(), 'chat')
        self.assertEqual([c.args[1] for c in fetch.call_args_list], [100, 100, 100])


if __name__ == '__main__':
    unittest.main()
