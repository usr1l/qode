"""Search feed parsing and provider behavior without Chrome, keys or public HTTP."""
from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from local_harness.config import RuntimeConfig
from local_harness.search_results import MAX_FEED_BYTES, parse_purili_results, parse_search_results
from local_harness.deepseek_launch import launch_patch as base_launch_patch
import test_tool_discovery as discovery_fixture

ROOT = Path(__file__).resolve().parents[1]


def feed(*items):
    return '<rss version="2.0"><channel>' + ''.join('<item>' + item + '</item>' for item in items) + '</channel></rss>'


class SearchResultsTests(unittest.TestCase):
    def test_sources_are_bounded_readable_deduplicated_and_citeable(self):
        result = parse_search_results(feed(
            '<title>Résumé &amp; schedule</title><link>https://example.test/a</link>'
            '<description><![CDATA[<b>Useful text</b><script>ignore me</script>]]></description>'
            '<pubDate>Fri, 06 Nov 2026 12:00:00 GMT</pubDate>',
            '<link>https://example.test/a</link><description>Duplicate</description>',
            '<link>https://example.test/b</link><title>' + 'long' * 100 + '</title>'
            '<description>' + 'word ' * 1000 + '</description><pubDate>invalid</pubDate>'))
        self.assertEqual(len(result['sources']), 2)
        self.assertEqual(result['sources'][0], {'url': 'https://example.test/a', 'title': 'Résumé & schedule',
            'snippet': 'Useful text', 'publishedAt': '2026-11-06T12:00:00+00:00'})
        self.assertEqual(len(result['sources'][1]['title']), 240)
        self.assertEqual(len(result['sources'][1]['snippet']), 1600)
        self.assertNotIn('publishedAt', result['sources'][1])
        self.assertFalse(result['truncated'])
        self.assertTrue(parse_search_results(feed('<link>https://example.test/a</link>',
            '<link>https://example.test/b</link>'), 1)['truncated'])

    def test_invalid_links_and_empty_results_never_invent_sources(self):
        links = ['file:///etc/passwd', 'javascript:alert(1)', 'https://user:password@example.test/',
                 'https://[bad/', 'https://example.test/a b', 'https://example.test/' + 'x' * 2100, '']
        self.assertEqual(parse_search_results(feed(*('<link>' + url + '</link>' for url in links))),
                         {'sources': [], 'truncated': False})
        self.assertEqual(parse_search_results(feed()), {'sources': [], 'truncated': False})

    def test_invalid_feeds_declarations_and_size_are_explicit_errors(self):
        for invalid in ['not XML', '<html>Challenge</html>', '<rss/>', '<rss><channel>',
                        '<!DOCTYPE rss><rss><channel/></rss>',
                        '<!DOCTYPE rss [<!ENTITY x "value">]><rss><channel/></rss>',
                        'x' * (MAX_FEED_BYTES + 1)]:
            with self.subTest(invalid=invalid[:70]), self.assertRaises(ValueError):
                parse_search_results(invalid)
        for value in [0, 21, True, '2']:
            with self.assertRaises(ValueError): parse_search_results(feed(), value)

    def test_site_filter_precedes_limit_and_checks_host_and_path_boundaries(self):
        matches = ['https://www.EXAMPLE.test/Press?year=2024', 'https://example.test/Press/release']
        others = ['https://notexample.test/Press', 'https://example.test.other.test/Press',
                  'https://other.test/?url=https://example.test/Press', 'https://example.test/Presses',
                  'https://example.test/press', 'https://example.test/Press/%2e%2e/home',
                  'https://example.test/Press%2frelease', 'https://example.test/Press/%2f../home',
                  r'https://other.test\sub.example.test/Press', 'https://example.test/home#/Press']
        urls = others + [matches[0], matches[0], matches[1]]
        for parser, body in [(parse_search_results, feed(*(f'<link>{url}</link>' for url in urls))),
                             (parse_purili_results, json.dumps({'results': [{'url': url} for url in urls]}))]:
            with self.subTest(parser=parser.__name__):
                query = '"press release" SITE:Example.Test/Press/'
                result = parser(body, 2, query)
                self.assertEqual([s['url'] for s in result['sources']], matches)
                self.assertFalse(result['truncated'])
                result = parser(body, 1, query)
                self.assertEqual([s['url'] for s in result['sources']], matches[:1])
                self.assertTrue(result['truncated'])
                empty = parser(body, 1, 'site:absent.test/records release')
                self.assertEqual(empty['sources'], [])
                self.assertFalse(empty['truncated'])
                self.assertIn('no links matching site:absent.test/records in this response', empty['content'])

    def test_ambiguous_site_syntax_preserves_provider_results(self):
        data = feed('<link>https://other.test/a</link>')
        ordinary = parse_search_results(data)
        self.assertEqual(parse_search_results(data, query='site:or.example.test/or press')['sources'], [])
        for query in ['-site:example.test', 'not site:example.test', '- site:example.test',
                      '"a site:example.test b"', "'a site:example.test b'", 'site:example.test"extra"',
                      'site:example.test site:second.test', 'site:example.test OR newspaper',
                      'site:example.test | newspaper', '(site:example.test) news',
                      'site:example.test/../news', 'site:*.example.test', 'site:example.test/news?tag=a']:
            with self.subTest(query=query):
                self.assertEqual(parse_search_results(data, query=query), ordinary)

    def test_purili_keeps_provider_order_for_valid_unique_public_links(self):
        rows = [
            {'url': 'https://example.test/a', 'title': 'An <b>article</b>',
             'description': 'Snippet<script>hidden</script>', 'favicon': 'https://other.test/icon'},
            {'url': 'https://example.test/a', 'title': 'Duplicate'},
            {'url': 'https://user:secret@example.test/'},
            {'url': 'file:///tmp/private'}, {'url': 'https://[invalid/'}, None,
            {'url': 'https://example.test/b', 'title': 'x' * 241, 'description': 'y' * 1601},
            {'url': 'https://example.test/c'},
        ]
        source = {'url': 'https://example.test/a', 'title': 'An article', 'snippet': 'Snippet'}
        data = json.dumps({'results': rows, 'hasNext': False})
        self.assertEqual(parse_purili_results(data, 1), {'sources': [source], 'truncated': True})
        result = parse_purili_results(data)
        self.assertEqual(result['sources'], [
            source, {'url': rows[6]['url'], 'title': 'x' * 240, 'snippet': 'y' * 1600}, rows[7]])
        self.assertFalse(result['truncated'])
        self.assertEqual(parse_purili_results('{"results": []}'), {'sources': [], 'truncated': False})
        for invalid in ('<html>Challenge</html>', '{}', '[]', '{"results":true}', 'x' * (MAX_FEED_BYTES + 1)):
            with self.subTest(invalid=invalid[:50]), self.assertRaises(ValueError):
                parse_purili_results(invalid)

    def test_launch_reads_explicit_provider_for_both_interfaces(self):
        env_name = 'LOCAL_HARNESS_WEB_SEARCH_PROVIDER'
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, clear=True):
            path = Path(directory) / 'qode.json'
            path.write_text('{"schema_version": 3}')
            self.assertEqual(RuntimeConfig.from_env(path).web_search_provider, 'bing-rss')
            saved = '{"schema_version": 3, "web_search_provider": "purili"}'
            path.write_text(saved)
            self.assertEqual(RuntimeConfig.from_env(path).web_search_provider, 'purili')
            with patch.dict(os.environ, {env_name: 'bing-rss'}):
                self.assertEqual(RuntimeConfig.from_env(path).web_search_provider, 'bing-rss')
            with patch.dict(os.environ, {env_name: 'unknown'}), self.assertRaisesRegex(ValueError, 'web_search_provider'):
                RuntimeConfig.from_env(path)
            config = RuntimeConfig.from_env(path)
            self.assertEqual(path.read_text(), saved)
            for web in (False, True):
                rows = base_launch_patch(config, config.endpoint, web=web,
                                         catalog=SimpleNamespace(selected='fixture', entries=[], bindings={}))
                web_config = next(row['config'] for row in rows if row.get('id') == 'web')
                adapter = next(entry['config'] for row in rows for entry in row.get('insert', [])
                               if entry['id'] == 'qode-web-search')
                self.assertEqual(web_config, {'searchProvider': 'qode-purili', 'fetchProvider': 'http'})
                self.assertEqual(adapter['provider'], 'purili')

    @unittest.skipUnless(shutil.which('node'), 'Node unavailable')
    def test_native_provider_bridge_and_failure_cleanup(self):
        subprocess.run(['node', str(ROOT/'tests/test_web_search.mjs'), sys.executable],
                       check=True, capture_output=True, timeout=20)


@unittest.skipUnless(os.environ.get('QODE_TEST_DEEPSEEK') == '1', 'set QODE_TEST_DEEPSEEK=1 for native checks')
class NativeWebSearchTests(unittest.TestCase):
    def setUp(self):
        self.fixture = discovery_fixture.NativeToolDiscoveryTests('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def overlay(self, config, *args, **kwargs):
        return base_launch_patch(config, *args, **kwargs) + [
            {'id': 'web', 'config': {'searchProvider': 'qode-' + config.web_search_provider,
                                    'fetchProvider': 'qode-fixture-http'}},
            {'insert': [{'id': 'fixture-web-search', 'name': str(ROOT/'tests/fixtures/search_provider.mjs')}]}]

    def test_search_and_read_sources_without_loading_browser_tools_or_starting_chrome(self):
        f = self.fixture
        f.responses = [[('web_search', {'queries': ['basketball today']})],
                       [('web_fetch', {'url': 'https://example.test/schedule'})]]
        with patch('test_tool_discovery.launch_patch', side_effect=self.overlay):
            f.run_turn(prompt='Search the internet for today’s basketball schedule and read a source.')
        self.assertEqual(len(f.requests), 3)
        self.assertIn('web_search', f.names(f.requests[0]))
        self.assertIn('web_fetch', f.names(f.requests[0]))
        self.assertNotIn('browser', f.names(f.requests[0]))
        self.assertIn('SEARCH_SOURCE_FIXTURE', json.dumps(f.requests[1]['messages']))
        self.assertIn('PAGE SOURCE FIXTURE', json.dumps(f.requests[2]['messages']))
        self.assertNotIn('SECRET_SCRIPT', json.dumps(f.requests[2]['messages']))
        self.assertFalse((Path(f.config.state_dir)/'browser').exists())

    def test_failed_searches_return_feedback_without_ending_turn_or_starting_browser(self):
        f = self.fixture
        f.responses = [[('web_search', {'queries': ['FAIL_SEARCH_FIXTURE ' + str(index)]})] for index in range(4)]
        with patch('test_tool_discovery.launch_patch', side_effect=self.overlay):
            f.run_turn()
        self.assertEqual(len(f.requests), 5)
        self.assertIn('HTTP 429', json.dumps(f.requests[-1]['messages']))
        self.assertIn('The last two retrievals failed', json.dumps(f.requests[-1]['messages']))
        self.assertFalse((Path(f.config.state_dir)/'browser').exists())

    def test_explicit_purili_search_reaches_the_next_native_request(self):
        f = self.fixture
        f.config = replace(f.config, web_search_provider='purili')
        f.responses = [[('web_search', {'queries': ['basketball today']})]]
        with patch('test_tool_discovery.launch_patch', side_effect=self.overlay):
            f.run_turn()
        result = json.dumps(f.requests[1]['messages'])
        self.assertIn('PURILI_SOURCE_FIXTURE', result)
        self.assertNotIn('SEARCH_SOURCE_FIXTURE', result)

    def test_mixed_site_queries_keep_scoped_gap_and_matching_source_in_native_tool_result(self):
        f = self.fixture
        f.responses = [[('web_search', {'queries': ['site:missing.test schedule', 'site:example.test schedule']})]]
        with patch('test_tool_discovery.launch_patch', side_effect=self.overlay):
            f.run_turn()
        result = '\n'.join(message['content'] for message in f.requests[1]['messages'] if message['role'] == 'tool')
        self.assertIn('no links matching site:missing.test in this response', result)
        self.assertIn('SEARCH_SOURCE_FIXTURE', result)
