"""Bounded search results; no network, browser, credentials or model access."""

from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
import json
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

MAX_FEED_BYTES = 524288


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def _text(value, limit):
    parser = _Text()
    parser.feed(unescape(value or ''))
    return ' '.join(' '.join(parser.parts).split())[:limit]


def _validate_input(feed, maximum):
    if not isinstance(feed, str) or len(feed.encode('utf-8')) > MAX_FEED_BYTES:
        raise ValueError('Search feed exceeds its size limit')
    if type(maximum) is not int or not 1 <= maximum <= 20:
        raise ValueError('Search result limit must be from 1 through 20')


def _valid_url(url):
    try:
        parsed = urlsplit(url)
        return (parsed.scheme in ('http', 'https') and parsed.hostname and parsed.username is None
                and parsed.password is None and len(url) <= 2048
                and not any(ord(char) < 33 or ord(char) == 127 for char in url))
    except ValueError:
        return False


def parse_search_results(feed, maximum=10):
    _validate_input(feed, maximum)
    if '<!DOCTYPE' in feed.upper() or '<!ENTITY' in feed.upper():
        raise ValueError('Search feed contains an unsupported XML declaration')
    try:
        root = ET.fromstring(feed)
    except ET.ParseError as error:
        raise ValueError('Search engine returned invalid RSS') from error
    channel = root.find('channel')
    if root.tag != 'rss' or channel is None:
        raise ValueError('Search engine returned a page instead of RSS; it may require a challenge')
    sources, seen = [], set()
    for item in channel.findall('item'):
        url = (item.findtext('link') or '').strip()
        if url in seen or not _valid_url(url):
            continue
        seen.add(url)
        source = {'url': url, 'title': _text(item.findtext('title'), 240),
                  'snippet': _text(item.findtext('description'), 1600)}
        try:
            date = item.findtext('pubDate')
            if date:
                source['publishedAt'] = parsedate_to_datetime(date).isoformat()
        except (ValueError, TypeError, OverflowError):
            pass
        sources.append(source)
    return {'sources': sources[:maximum], 'truncated': len(sources) > maximum}


def parse_purili_results(feed, maximum=10):
    _validate_input(feed, maximum)
    try:
        page = json.loads(feed)
    except (ValueError, RecursionError) as error:
        raise ValueError('Purili returned invalid JSON') from error
    if not isinstance(page, dict) or not isinstance(page.get('results'), list):
        raise ValueError('Purili returned an invalid search response')
    sources, seen = [], set()
    for item in page['results']:
        if not isinstance(item, dict) or not isinstance(item.get('url'), str):
            continue
        url = item['url'].strip()
        if url in seen or not _valid_url(url):
            continue
        if len(sources) == maximum:
            return {'sources': sources, 'truncated': True}
        source = {'url': url}
        for key, field, limit in (('title', 'title', 240), ('snippet', 'description', 1600)):
            text = item.get(field)
            if isinstance(text, str) and text.strip():
                source[key] = _text(text, limit)
        seen.add(url)
        sources.append(source)
    return {'sources': sources, 'truncated': False}
