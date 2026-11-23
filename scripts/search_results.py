#!/usr/bin/env python3
"""Parse one bounded search feed over stdin; never accesses the network."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_harness.search_results import MAX_FEED_BYTES, parse_purili_results, parse_search_results

if __name__ == '__main__':
    try:
        raw = sys.stdin.buffer.read(MAX_FEED_BYTES * 6 + 1025)
        if len(raw) > MAX_FEED_BYTES * 6 + 1024:
            raise ValueError('Search parser request exceeds its size limit')
        request = json.loads(raw)
        parsers = {'bing-rss': parse_search_results, 'purili': parse_purili_results}
        parser = parsers.get(request.get('provider', 'bing-rss'))
        if parser is None:
            raise ValueError('Unsupported search provider')
        print(json.dumps(parser(request['feed'], request.get('maximum', 10), request.get('query', '')),
                         ensure_ascii=False))
    except Exception as error:
        print(json.dumps({'error': str(error)}))
        sys.exit(1)
