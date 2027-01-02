"""Send the report as plain text with bold Telegram reversal headings."""
import os
import re
import sys
from pathlib import Path

import requests


def split_message(text, limit=1800):
    parts = []
    chunk = ''
    for line in text.splitlines(keepends=True):
        while len(line) > limit:
            if chunk:
                parts.append(chunk)
                chunk = ''
            parts.append(line[:limit])
            line = line[limit:]
        if len(chunk) + len(line) > limit:
            parts.append(chunk)
            chunk = ''
        chunk += line
    if chunk.strip():
        parts.append(chunk)
    return parts


def telegram_payload(chat_id, text):
    """Telegram entity positions are UTF-16 code units within each message."""
    payload = {'chat_id': chat_id, 'text': text}
    bold = [
        {'type': 'bold', 'offset': len(text[:m.start(1)].encode('utf-16-le')) // 2,
         'length': len(m.group(1).encode('utf-16-le')) // 2}
        for m in re.finditer(r'(?m)^🔴 (出现反转组合) 🔴(?=\r?$)', text)
    ]
    if bold:
        payload['entities'] = bold
    return payload


def send(text):
    token = os.environ['TELEGRAM_BOT_TOKEN']
    chat = os.environ['TELEGRAM_CHAT_ID']
    # Accept the original V6.9.0 report as well as the new heading.
    text = re.sub(r'(?m)^🔄 出现反转组合(?=\r?$)', '🔴 出现反转组合 🔴', text)
    for part in split_message(text):
        try:
            result = requests.post(f'https://api.telegram.org/bot{token}/sendMessage',
                                   json=telegram_payload(chat, part), timeout=45)
            if not result.ok or not result.json().get('ok'):
                raise RuntimeError('Telegram rejected message')
        except requests.RequestException:
            raise RuntimeError('Telegram request failed') from None


if __name__ == '__main__':
    send(Path(sys.argv[1]).read_text(encoding='utf-8'))
