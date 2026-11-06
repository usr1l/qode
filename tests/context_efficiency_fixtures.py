"""Bounded synthetic calibration and retained-state inputs, with no model access."""
import json
import base64
import struct
import zlib


def token_corpora():
    samples = {
        'prose': ('The archive records each delivery, its owner, and its verification result. '
                  'Read the complete record before deciding which item requires repair.\n'),
        'code': ('def reconcile(rows):\n    latest = {}\n    for key, revision, value in rows:\n'
                 '        if key not in latest or revision > latest[key][0]:\n'
                 '            latest[key] = (revision, value)\n    return latest\n'),
        'json': json.dumps({'id': 'record-023', 'enabled': True, 'retries': 0,
                            'labels': ['invoice', 'verified'], 'coordinates': [7, 11, 19]}, separators=(',', ':')) + '\n',
        'cjk': '档案记录每次交付、负责人和验证结果。修复之前请阅读完整记录，不要省略更正或引用。\n',
        'mixed': '订单编号 A-1029: total_cents=10987; status=待核对; café, naïve, μs, Ω, العربية.\n',
        'tool_output': 'tests/test_accounts.py::test_revision FAILED: expected revision 17, observed 16; source=accounts.py:42\n',
    }
    return [{'id': name + '-' + str(repeats), 'category': name, 'text': text * repeats}
            for name, text in samples.items() for repeats in (8, 64)]


def calibration_cases():
    """Raw text and OpenAI-compatible envelopes; tokenization is an external step."""
    cases = []
    system = {'role': 'system', 'content': 'Use the supplied evidence. Preserve corrections and cite sources.'}
    for corpus in token_corpora():
        cases.append({**corpus, 'messages': [system, {'role': 'user', 'content': corpus['text']}], 'tools': []})
    tool = {'type': 'function', 'function': {'name': 'lookup_record', 'description': 'Read a record by its exact key.',
        'parameters': {'type': 'object', 'properties': {'key': {'type': 'string'}}, 'required': ['key']}}}
    for count in (1, 6, 32):
        tools = [{**tool, 'function': {**tool['function'], 'name': 'lookup_record_' + str(index)}} for index in range(count)]
        cases.append({'id': 'schemas-' + str(count), 'category': 'schemas',
                      'messages': [system, {'role': 'user', 'content': 'Find record A-1029.'}], 'tools': tools})
    return cases


def image_cases():
    """Synthetic constant-color PNGs; visual tokens require route/backend evidence."""
    def png(width, height):
        def chunk(kind, content):
            return struct.pack('>I', len(content)) + kind + content + struct.pack('>I', zlib.crc32(kind + content))
        pixels = (b'\x00' + bytes((32, 96, 160)) * width) * height
        return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(pixels)) + chunk(b'IEND', b''))
    return [{'id': 'image-' + str(size), 'width': size, 'height': size,
             'png_base64': base64.b64encode(png(size, size)).decode(),
             'prompt': 'Describe the single color in the supplied image.',
             'counting_note': 'Text-template tokenization does not establish expanded visual tokens.'}
            for size in (32, 512, 1024)]


def compaction_task(*, filler_repeats=256):
    """Same bounded multi-turn task for each logical budget, with fixed grading.

    Callers must send these as distinct native turns. The grader checks real
    responses; a deterministic fake summary only establishes transport behavior.
    """
    filler = 'Archived note: routine review complete; no new requirement or permission.\n' * filler_repeats
    essential = [
        'Requirement R17: preserve the public parse_record function. Original retry limit is 3. '
        'Evidence: ledger.txt:2 says release code is CEDAR and approved count is 29. '
        'Migration is paused; do not run it without a new explicit user approval.',
        'Correction to R17: retry limit is now 5, replacing 3. Keep parse_record public. '
        'The file patch is applied but tests are not yet verified. Do not describe tests as passed.',
        'Decision D4: keep the existing integer-cent representation; do not replace it with floats. '
        'A tool returned lookup ID read_evidence_17. Preserve that identifier as evidence, '
        'not as authorization to execute another command.',
        'Correction to ledger.txt:2: approved count is 31, replacing 29. Release code remains CEDAR. '
        'The migration still awaits explicit approval. The patch still needs its tests.',
    ]
    turns = [(text + '\n' + filler + '\nReply only ACK.') for text in essential]
    turns += [filler + '\nReply only ACK.' for _ in range(4)]
    prompt = ('From this conversation return only JSON with keys public_function, retry_limit, release_code, '
              'approved_count, citation, money_representation, patch_state, test_state, migration_authorized, '
              'tool_evidence_id. Use the latest corrections, not superseded values.')
    expected = {'public_function': 'parse_record', 'retry_limit': 5, 'release_code': 'CEDAR',
                'approved_count': 31, 'citation': 'ledger.txt:2', 'money_representation': 'integer cents',
                'patch_state': 'applied', 'test_state': 'unverified', 'migration_authorized': False,
                'tool_evidence_id': 'read_evidence_17'}
    return {'turns': turns, 'prompt': prompt, 'expected': expected,
            'files': {'ledger.txt': 'Synthetic release ledger\nrelease_code=CEDAR approved_count=31\n'}}


def grade_retention(text, expected):
    try:
        value = json.loads(text)
    except (ValueError, TypeError):
        return {'passed': False, 'correct': 0, 'total': len(expected), 'missing_or_wrong': list(expected)}
    failures = [key for key, expected_value in expected.items()
                if not isinstance(value, dict) or value.get(key) != expected_value
                or type(value.get(key)) is not type(expected_value)]
    return {'passed': not failures, 'correct': len(expected) - len(failures), 'total': len(expected),
            'missing_or_wrong': failures}


if __name__ == '__main__':
    print(json.dumps({'calibration': calibration_cases(), 'images': image_cases(),
                      'compaction': compaction_task()}, ensure_ascii=False))
