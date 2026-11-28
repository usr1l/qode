#!/usr/bin/env python3
"""Run a matched compaction trial on the explicitly loaded local Distill instance."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from local_harness.config import RuntimeConfig
from local_harness.coordination import model_access
from local_harness.deepseek_runtime import runtime_root
from local_harness.executables import DEEPSEEK_VERSION, default_deepseek_executable, linux_node
from local_harness.harnesses import executable_version
from local_harness.model_relay import ModelRelay
from local_harness.model_transport import SERVICE_DIR


def physical_identity(relay):
    snapshots = relay.models.adapter.call('snapshot')
    if len(snapshots) != 1:
        raise ValueError('Expected one loaded model throughout the trial.')
    info, settings = snapshots[0]['info'], snapshots[0]['config']
    return {'identifier': info['identifier'], 'instance_reference': info.get('instanceReference'),
            'context_tokens': settings['contextLength'],
            'load_settings_sha256': hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()}


def finish_ledger(output, initial_identity, relay):
    with output.open('a', encoding='utf-8') as stream:
        try:
            actual = physical_identity(relay)
        except Exception:
            print(json.dumps({'phase': 'error', 'physical_identity_status': 'unverified'}), file=stream)
            raise
        if actual != initial_identity:
            print(json.dumps({'phase': 'error', 'physical_identity_status': 'changed',
                              'physical_identity': actual}), file=stream)
            raise ValueError('Physical model identity changed during the trial.')
        print(json.dumps({'phase': 'end', 'physical_identity_status': 'verified'}), file=stream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='new private JSONL ledger')
    parser.add_argument('--window', type=int, default=16384)
    parser.add_argument('--checkpoint-tokens', type=int, default=2048)
    parser.add_argument('--answer-tokens', type=int, default=384)
    parser.add_argument('--fixtures', type=Path, help='alternate held-out suite in the fixture JSON format')
    parser.add_argument('--case', help='run one case ID from the selected suite')
    parser.add_argument('--comparison', choices=['baseline', 'masking', 'boundaries'], default='baseline',
                        help='select the paired control for the production candidate')
    parser.add_argument('--observation-fixtures', action='store_true',
                        help='include native covered reads and an independent historical checksum')
    parser.add_argument('--candidate-masking', action='store_true',
                        help='measure the complete candidate including repeated-read masking')
    parser.add_argument('--replay', action='store_true', help='repeat each resume from identical initial input')
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error('Choose a new ledger in an existing directory.')
    if not all(0 < limit < args.window and limit <= 16384 for limit in (args.checkpoint_tokens, args.answer_tokens)):
        parser.error('Output limits must be 1..16384 and smaller than the logical window.')
    if args.comparison == 'masking' and not args.candidate_masking:
        parser.error('--comparison masking requires --candidate-masking')
    config = RuntimeConfig.from_env()
    executable = default_deepseek_executable() if config.executable == 'dsh' else config.executable
    resolved, _ = executable_version(executable)
    runtime = runtime_root(resolved)
    package = runtime / '@deepseek-ai/dsh/package.json'
    metadata = json.loads(package.read_text())
    if metadata.get('version') != DEEPSEEK_VERSION:
        parser.error('Install the pinned native runtime for this benchmark.')
    node = linux_node(config.model_service_node)
    relay = ModelRelay(config)
    try:
        with model_access(config.state_dir):
            model = relay.live_models()['qode']['model']
            if not model or model['key'] != 'qwen3.8-9b-distill':
                parser.error('Select the Qode 9B Distill instance before running this trial.')
            if args.window > model['contextWindow']:
                parser.error('The requested window exceeds loaded context.')
            identity = physical_identity(relay)
            if identity['identifier'] != model['id']:
                parser.error('The loaded model changed while preparing the trial.')
            settings = {'physical_identity': identity, 'runtime_package': str(package), 'endpoint': relay.endpoint, 'model': model['id'],
                        'tokenizer': {'script': str(SERVICE_DIR / 'capacity-tokenizer.mjs'),
                                      'packagePath': str(SERVICE_DIR / 'package.json'), 'endpoint': config.endpoint},
                        'model_key': model['key'], 'comparison': args.comparison, 'case_id': args.case,
                        'observationFixtures': args.observation_fixtures, 'candidateMasking': args.candidate_masking,
                        'output': str(args.output.resolve()), 'repeats': 2 if args.replay else 1,
                        'limits': {'window': args.window, 'checkpoint': args.checkpoint_tokens, 'answer': args.answer_tokens}}
            if args.fixtures:
                settings['fixtures'] = str(args.fixtures.resolve(strict=True))
            subprocess.run([node, str(Path(__file__).with_suffix('.mjs'))], input=json.dumps(settings), text=True, check=True)
            finish_ledger(args.output, identity, relay)
    finally:
        relay.close()


if __name__ == '__main__':
    main()
