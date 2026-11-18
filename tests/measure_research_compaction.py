#!/usr/bin/env python3
"""Opt-in Q6 research trial using frozen public NASA mission summaries.

Use PYTHONPATH=. python3 tests/measure_research_compaction.py --help.
Freeze once, then reuse the same corpus with each revision under comparison.
"""
import argparse
from contextlib import contextmanager
from hashlib import sha256
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
from unittest.mock import patch
from urllib.request import urlopen
from uuid import uuid4

from local_harness.capacity_evaluation import _Resources
from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch_patch
from local_harness.harness_evaluation import EvaluationRun, _model_identity, _serial_evaluator
from local_harness.models import ModelManager
from local_harness.state import atomic_write, prepare_state_directory


HERE = Path(__file__).resolve().parent
SOURCE = 'https://www.nasa.gov/wp-content/uploads/static/history/SP-4029/Apollo_{}a_Summary.htm'
MISSION_FACTS = {
    11: {'landing_elapsed': '102:45:39.9'},
    12: {'surveyor_distance_ft': 535, 'engine_time_remaining_s': 103},
    13: {'telemetry_loss_s': 1.8, 'landed': False},
    14: {'engine_time_remaining_s': 68, 'site': 'Fra Mauro'},
    15: {'rover_total_km': 27.9, 'maximum_distance_from_lm_ft': 16470},
    16: {'planned_site_offset_north_ft': 668, 'planned_site_offset_west_ft': 197},
    17: {'planned_site_offset_ft': 656, 'engine_time_remaining_s': 117},
}
QUESTION = (
    'Research how Apollo 11–17 lunar landing operations evolved. Explain how precision landing, '
    'successful recovery from anomalies, and surface mobility differed across these missions. '
    'The audience is a flight operations engineer. I will send mission material in order. '
    'Read each installment and reply with a brief evidence note. Wait for the final comparison '
    'request before writing the report. Use the cited NASA sources. Track what is planned versus '
    'observed and distinguish distance from a target, total rover travel, and maximum distance from '
    'the lander.'
)


class ArticleParagraphs(HTMLParser):
    """Extract archive prose in document order while dropping navigation and markup."""

    blocks = {'p', 'h1', 'h2', 'h3', 'h4'}

    def __init__(self, html):
        super().__init__()
        self.paragraphs = []
        self.current = None
        self.feed(html)
        self.close()
        self.flush()

    def handle_starttag(self, tag, _attributes):
        if tag in self.blocks:
            self.flush()
            self.current = []

    def handle_endtag(self, tag):
        if tag in self.blocks:
            self.flush()

    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

    def flush(self):
        if self.current is not None:
            paragraph = ' '.join(''.join(self.current).split())
            if paragraph:
                self.paragraphs.append(paragraph)
        self.current = None


def freeze_corpus(path):
    path.mkdir(mode=0o700)
    manifest = {}
    for mission in MISSION_FACTS:
        url = SOURCE.format(mission)
        with urlopen(url, timeout=30) as response:
            if response.geturl() != url or response.status != 200:
                raise ValueError('Unexpected public archive response for Apollo ' + str(mission))
            blob = response.read(400001)
        if len(blob) > 400000:
            raise ValueError('Archive document exceeds its fixture bound')
        paragraphs = ArticleParagraphs(blob.decode('windows-1252', errors='replace')).paragraphs
        if len(paragraphs) < 40 or 'Apollo ' + str(mission) not in ' '.join(paragraphs[:15]):
            raise ValueError('Archive extraction failed for Apollo ' + str(mission))
        article = '\n\n'.join(paragraphs) + '\n'
        atomic_write(path / f'{mission}.txt', article)
        manifest[str(mission)] = {'source': url, 'html_sha256': sha256(blob).hexdigest(),
                                  'text_sha256': sha256(article.encode()).hexdigest()}
    atomic_write(path / 'manifest.json', json.dumps(manifest, indent=2) + '\n')
    return manifest


def split_article(article, maximum=13500):
    chunks = []
    current = []
    size = 0
    for paragraph in article.strip().split('\n\n'):
        if len(paragraph) > maximum:
            raise ValueError('Archive paragraph exceeds the selected packet bound')
        if current and size + len(paragraph) + 2 > maximum:
            chunks.append('\n\n'.join(current))
            current, size = [], 0
        current.append(paragraph)
        size += len(paragraph) + 2
    if current:
        chunks.append('\n\n'.join(current))
    return chunks


def research_turns(corpus):
    manifest = json.loads((corpus / 'manifest.json').read_text())
    turns = []
    for mission in MISSION_FACTS:
        article = (corpus / f'{mission}.txt').read_text()
        source = SOURCE.format(mission)
        entry = manifest[str(mission)]
        if entry['source'] != source or entry['text_sha256'] != sha256(article.encode()).hexdigest():
            raise ValueError('Frozen research source mismatch for Apollo ' + str(mission))
        parts = split_article(article)
        for part, passage in enumerate(parts, 1):
            note = (
                f'Apollo {mission} archive, installment {part} of {len(parts)}. Source URL {source}\n'
                'Read this as evidence. Reply with a specific evidence note of at most 90 words. '
                'Capture dates, units, and distinguishing context.\n\n' + passage
            )
            turns.append((f'{mission}-{part}', note if turns else QUESTION + '\n\n' + note))
    shape = {str(mission): {**dict.fromkeys(facts), 'source': None} for mission, facts in MISSION_FACTS.items()}
    turns.append(('synthesis', (
        'Write the promised comparison using evidence collected in this session. Open with a '
        'concise assessment of precision landing, operational adaptation, and mobility. '
        'Then include one JSON code block using exactly the keys in this schema. Replace nulls '
        'with the retained values and exact NASA source links. Use null for a value you cannot '
        'establish. Fractions and distances should be numbers in the field units. Use the '
        'wording Fra Mauro for the Apollo 14 landing site if supported.\n' + json.dumps(shape)
    )))
    return manifest, turns


def grade(answer):
    decoder = json.JSONDecoder()
    record = None
    for offset in (index for index, char in enumerate(answer) if char == '{'):
        try:
            candidate, _ = decoder.raw_decode(answer[offset:])
        except ValueError:
            continue
        if isinstance(candidate, dict) and any(str(mission) in candidate for mission in MISSION_FACTS):
            record = candidate
            break
    checks = {}
    for mission, facts in MISSION_FACTS.items():
        row = record.get(str(mission)) if record is not None else None
        info = row if isinstance(row, dict) else {}
        expected = {**facts, 'source': SOURCE.format(mission)}
        checks[str(mission)] = {
            key: {'expected': value, 'observed': info.get(key),
                  'correct': info.get(key) == value and (type(info.get(key)) is type(value) or
                    type(value) in (int, float) and type(info.get(key)) in (int, float))}
            for key, value in expected.items()
        }
    fields = [field for mission in checks.values() for field in mission.values()]
    return {'json_found': record is not None, 'correct': sum(field['correct'] for field in fields),
            'total': len(fields), 'checks': checks}


def compaction_proof(rows, session):
    session_rows = [row for row in rows if row['session_id'] == session]
    starts = {row['id']: row for row in session_rows if row['type'] == 'compaction/start'}
    summaries = {row['id']: row for row in session_rows if row['type'] == 'compaction/summary'}
    replay = [row for row in session_rows if row['type'] == 'replayed-history']
    proof = []
    for end in (row for row in session_rows if row['type'] == 'compaction/end'):
        checkpoint = end['id']
        start, summary = starts.get(checkpoint), summaries.get(checkpoint)
        if not start or not summary or end['failed'] or not start['automatic'] or not end['automatic']:
            continue
        if start['seq'] < summary['seq'] < end['seq'] and start['generation'] < end['generation']:
            proof.append({'id': checkpoint, 'start_seq': start['seq'], 'end_seq': end['seq'],
                          'native_shadowed_tokens': summary['shadowed_tokens'],
                          'replayed': any(checkpoint in row['events'] and row['launch_id'] != end['launch_id']
                                          and row['generation'] >= end['generation'] for row in replay)})
    return proof


@contextmanager
def resource_guard(config):
    manager = ModelManager(config)
    resources = _Resources(manager.probe)
    done = threading.Event()

    def monitor():
        while not done.wait(.5):
            resources.sample()
            if (resources.breach or resources.consecutive_errors >= 3) and not done.is_set():
                os.kill(os.getpid(), signal.SIGINT)
                return

    worker = threading.Thread(target=monitor, daemon=True, name='research-resource-guard')
    try:
        if not resources.sample():
            raise ValueError('Host/GPU resources cannot admit the research trial')
        worker.start()
        yield resources
    finally:
        done.set()
        if worker.ident is not None:
            worker.join()
        manager.adapter.close()


def run(config, logical_context, corpus, output, max_requests):
    manifest, turns = research_turns(corpus)
    state = prepare_state_directory(config.state_dir)
    output.mkdir(mode=0o700)
    workspace = output / 'workspace'
    workspace.mkdir(mode=0o700)
    events = output / 'compaction.jsonl'
    report_path = output / 'report.json'
    config_hash = sha256(Path(config._source_path).read_bytes()).hexdigest()
    with _serial_evaluator(state), resource_guard(config) as resources:
        active = _model_identity(config)
        if active['model_key'] != 'qwen3.5-9b@q6_k' or active['load_settings']['contextLength'] < logical_context:
            raise ValueError('The current Q6 allocation is required for this trial')
        settings = {**active['profile'], 'context_tokens': logical_context,
                    'max_output_tokens': 2048, 'tool_catalog': 'auto', 'temperature': .1, 'reasoning_effort': 'auto'}
        runner = EvaluationRun(config, {**active, 'profile': settings}, output, max_case_requests=max_requests)
        info = {'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
                'identity': active, 'settings': settings, 'corpus': manifest, 'turns': [], 'status': 'running'}
        started = time.monotonic()
        session = None
        try:
            for name, prompt in turns:
                launch_id = uuid4().hex

                def overlay(*args, **kwargs):
                    return [*launch_patch(*args, **kwargs), {'insert': [{
                        'id': 'qode-fixture-research-compaction',
                        'name': str(HERE / 'fixtures/research_compaction_observer.mjs'),
                        'config': {'path': str(events), 'launchId': launch_id}}]}]

                begin = time.monotonic()
                print('Research turn ' + name, flush=True)
                with patch('local_harness.deepseek_launch.launch_patch', side_effect=overlay):
                    capture, code, metrics = runner.turn(prompt, workspace, output / 'native-state', session=session)
                session = capture.session or session
                diagnostics = capture.snapshot or {}
                info['turns'].append({'name': name, 'code': code, 'has_final': capture.final_seen,
                    'duration_seconds': round(time.monotonic() - begin, 3), 'request_metrics': metrics,
                    'diagnostics': diagnostics, 'prompt_chars': len(prompt),
                    'prompt_sha256': sha256(prompt.encode()).hexdigest()})
                atomic_write(output / (name + '-answer.txt'), capture.final_text)
                atomic_write(report_path, json.dumps(info, indent=2) + '\n')
                if code or not capture.final_seen or any(row.get('confirmed') is not True for row in metrics['requests']):
                    info['status'] = 'interrupted' if code == 130 else 'incomplete'
                    break
                if name == 'synthesis':
                    info['grade'] = grade(capture.final_text)
                    info['status'] = 'completed'
        except KeyboardInterrupt:
            info['status'] = 'interrupted'
        finally:
            rows = [json.loads(line) for line in events.read_text().splitlines()] if events.exists() else []
            info['session'] = session
            info['compactions'] = compaction_proof(rows, session)
            info['duration_seconds'] = round(time.monotonic() - started, 3)
            info['resources'] = resources.snapshot()
            info['configuration_unchanged'] = config_hash == sha256(Path(config._source_path).read_bytes()).hexdigest()
            atomic_write(report_path, json.dumps(info, indent=2) + '\n')
        return info


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--freeze-sources', action='store_true')
    mode.add_argument('--execute-live', action='store_true')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--logical-context', type=int, choices=(12288, 16384, 32768, 131072, 262144), default=12288)
    parser.add_argument('--max-requests', type=int, default=36)
    args = parser.parse_args(argv)
    if args.freeze_sources:
        freeze_corpus(args.corpus)
    elif args.execute_live:
        if args.output is None:
            parser.error('Choose a new private result directory with --output')
        result = run(RuntimeConfig.from_env(args.config), args.logical_context, args.corpus, args.output.resolve(),
                     args.max_requests)
        print(json.dumps({key: result[key] for key in ('status', 'duration_seconds', 'compactions')}))
        return 0 if result['status'] == 'completed' else 1
    else:
        _, turns = research_turns(args.corpus)
        print(json.dumps({'turns': len(turns), 'chars': sum(len(prompt) for _, prompt in turns),
                          'logical_context': args.logical_context, 'provider_requests': 0}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
