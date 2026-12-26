import logging
import os
import sys
import time
from pathlib import Path

import requests
import telegram
from dotenv import load_dotenv
from telegram.error import BadRequest, NetworkError, RetryAfter, TelegramError, Unauthorized
from telegram.utils.request import Request

from telegram_logging import TelegramLogsHandler


LONG_POLLING_URL = 'https://dvmn.org/api/long_polling/'
logger = logging.getLogger(__name__)


def format_review(attempt):
    result = (
        'К сожалению, в работе нашлись ошибки.'
        if attempt['is_negative'] else
        'Преподавателю всё понравилось, можно приступать к следующему уроку!'
    )
    message = f"Преподаватель проверил работу «{attempt['lesson_title']}»!\n\n{result}"
    if attempt.get('lesson_url'):
        message = f"{message}\n\n{attempt['lesson_url']}"
    return message


def fetch_reviews(session, timestamp, read_timeout):
    response = session.get(
        LONG_POLLING_URL,
        params={'timestamp': timestamp},
        timeout=(10, read_timeout),
    )
    response.raise_for_status()
    return response.json()


def notify_reviews(bot, chat_id, attempts, retry_delay):
    for attempt in attempts:
        message = format_review(attempt)
        while True:
            try:
                bot.send_message(chat_id=chat_id, text=message)
                break
            except RetryAfter as error:
                logger.warning('Telegram rate limit; waiting before retrying.')
                time.sleep(error.retry_after)
            except (BadRequest, Unauthorized):
                raise
            except NetworkError:
                logger.warning('Telegram connection failed; retrying the same message.')
                time.sleep(retry_delay)


def watch_reviews(session, bot, chat_id, read_timeout=100, retry_delay=5):
    timestamp = time.time()
    while True:
        try:
            response = fetch_reviews(session, timestamp, read_timeout)
            if response['status'] == 'timeout':
                timestamp = response['timestamp_to_request']
            elif response['status'] == 'found':
                next_timestamp = response['last_attempt_timestamp']
                notify_reviews(bot, chat_id, response['new_attempts'], retry_delay)
                timestamp = next_timestamp
            else:
                raise ValueError('Unexpected Devman response status.')
        except requests.exceptions.ReadTimeout:
            continue
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            logger.warning('Devman connection failed; retrying with the same timestamp.')
            time.sleep(retry_delay)
        except requests.exceptions.HTTPError as error:
            status = error.response.status_code
            if 400 <= status < 500 and status != 429:
                raise
            logger.warning('Devman HTTP %s; retrying.', status)
            time.sleep(retry_delay)
        except (ValueError, KeyError):
            logger.exception('Unexpected Devman response; retrying with the same timestamp.')
            time.sleep(retry_delay)
        except TelegramError:
            raise
        except Exception:
            logger.exception('Review processing failed; retrying with the same timestamp.')
            time.sleep(retry_delay)


def main():
    load_dotenv(Path(__file__).resolve().parent / '.env')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    devman_token = os.getenv('DEVMAN_API_TOKEN')
    telegram_token = os.getenv('TELEGRAM_BOT_TOKEN')
    chat_id = os.getenv('TELEGRAM_CHAT_ID')
    if not all((devman_token, telegram_token, chat_id)):
        logger.error('Set DEVMAN_API_TOKEN, TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env.')
        return 1
    try:
        read_timeout = float(os.getenv('DEVMAN_READ_TIMEOUT', '100'))
        retry_delay = float(os.getenv('RETRY_DELAY', '5'))
        if read_timeout <= 0 or retry_delay <= 0:
            raise ValueError
    except ValueError:
        logger.error('DEVMAN_READ_TIMEOUT and RETRY_DELAY must be positive numbers.')
        return 1

    request = Request(
        proxy_url=os.getenv('PROXY_URL') or None,
        connect_timeout=10, read_timeout=30,
    )
    log_request = None
    log_handler = None
    try:
        bot = telegram.Bot(token=telegram_token, request=request)
        log_token = os.getenv('LOGGER_BOT_TOKEN')
        log_chat_id = os.getenv('LOGGER_CHAT_ID')
        if bool(log_token) != bool(log_chat_id):
            logger.error('Set both LOGGER_BOT_TOKEN and LOGGER_CHAT_ID, or neither.')
            return 1
        if log_token:
            if log_token == telegram_token:
                logger.error('Use a separate bot for LOGGER_BOT_TOKEN.')
                return 1
            log_request = Request(
                proxy_url=os.getenv('PROXY_URL') or None,
                connect_timeout=10, read_timeout=10,
            )
            log_bot = telegram.Bot(token=log_token, request=log_request)
            log_handler = TelegramLogsHandler(
                log_bot, log_chat_id, secrets=(devman_token, telegram_token, log_token),
            )
            log_handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))
            logging.getLogger().addHandler(log_handler)
        with requests.Session() as session:
            session.headers['Authorization'] = f'Token {devman_token}'
            logger.info('Waiting for Devman reviews. Press Ctrl+C to stop.')
            watch_reviews(session, bot, chat_id, read_timeout, retry_delay)
    except KeyboardInterrupt:
        logger.info('Stopped.')
    except requests.exceptions.HTTPError as error:
        logger.error('Devman rejected the request (HTTP %s). Check the API token.', error.response.status_code)
        return 1
    except TelegramError:
        logger.error('Telegram rejected the request. Check the bot token, chat ID and bot permissions.')
        return 1
    finally:
        if log_handler:
            logging.getLogger().removeHandler(log_handler)
            log_handler.close()
        if log_request:
            log_request.stop()
        request.stop()
    return 0


if __name__ == '__main__':
    sys.exit(main())
