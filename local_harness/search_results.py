"""Bounded search results; no network, browser, credentials or model access."""

from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
import json
import re
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

MAX_FEED_BYTES = 524288
_LABEL = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
_SITE = re.compile(rf'site:((?:{_LABEL}\.)+{_LABEL})((?:/[a-z0-9._~-]+)*/?)', re.I | re.ASCII)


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


def _single_site(query):
    # Quoted phrases are terms. Leave boolean expressions and unusual site syntax to the provider.
    terms = re.sub(r'''"[^"]*"|(?<!\w)'[^']*'(?!\w)''', '#', query)
    if terms.lower().count('site:') != 1 or any(char in terms for char in '"\\|()'):
        return None
    tokens = terms.split()
    if any(term.upper() in ('OR', 'NOT', '-') or term.startswith("'") for term in tokens):
        return None
    for term in tokens:
        scope = _SITE.fullmatch(term)
        if scope:
            host, path = scope.groups()
            if len(host) <= 253 and not {'.', '..'}.intersection(path.split('/')):
                return host.lower(), path.rstrip('/')
    return None


def _valid_url(url, site):
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if (parsed.scheme not in ('http', 'https') or not host or parsed.username is not None
                or parsed.password is not None or len(url) > 2048
                or any(ord(char) < 33 or ord(char) == 127 for char in url)):
            return False
        if not site:
            return True
        domain, prefix = site
        host = host.removesuffix('.')
        if ('\\' in parsed.netloc or '%' in parsed.netloc
                or (host != domain and not host.endswith('.' + domain))):
            return False
        if not prefix:
            return True
        # Ambiguous separators and dot segments can resolve outside the displayed directory.
        if (re.search(r'\\|%(?:2f|5c|25)', parsed.path, re.I)
                or {'.', '..'}.intersection(unquote(parsed.path).split('/'))):
            return False
        return parsed.path == prefix or parsed.path.startswith(prefix + '/')
    except ValueError:
        return False


def _search_page(sources, maximum, site):
    page = {'sources': sources[:maximum], 'truncated': len(sources) > maximum}
    if site and not sources:
        page['content'] = (f'The search provider returned no links matching site:{site[0]}{site[1]} '
                           'in this response. Try another query or navigate from the publisher.')
    return page


def parse_search_results(feed, maximum=10, query=''):
    _validate_input(feed, maximum)
    site = _single_site(query)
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
        if url in seen or not _valid_url(url, site):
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
    return _search_page(sources, maximum, site)


def parse_purili_results(feed, maximum=10, query=''):
    _validate_input(feed, maximum)
    site = _single_site(query)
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
        if url in seen or not _valid_url(url, site):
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
    return _search_page(sources, maximum, site)
