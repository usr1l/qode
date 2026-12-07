"""Serial native Qode programming evaluation with independently frozen checks."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from benchmarks.programming.cases import CASES
from benchmarks.programming.counterexamples import failure_evidence, feedback_text, repair_evidence
from benchmarks.programming.fixtures import contract_prompt, suite_hash, test_source
from benchmarks.programming.inline_answers import select_candidate, inline_prompt, solve_prompt
from benchmarks.programming import tutor_modes
from benchmarks.programming.repair_prompts import restart_prompt
from local_harness.config import RuntimeConfig
from local_harness.deepseek_launch import launch
from local_harness.harness_evaluation import EvaluationRun, _model_identity, _serial_evaluator
from local_harness.programming_checks import check_python, _read
from local_harness.state import prepare_state_directory
from local_harness.tutor_instructions import solve_thread_settings


def save(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(path)


def skill_hash():
    digest = hashlib.sha256()
    for path in sorted((ROOT/'skills/programming-tutor').rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            digest.update(str(path.relative_to(ROOT)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def run_case(config, identity, case, directory, *, skill, budget, revisions, response_format='workspace',
             overrides=None, feedback_mode='legacy'):
    directory.mkdir(mode=0o700)
    workspace = directory/'workspace'; workspace.mkdir(mode=0o700)
    if skill:
        skills = workspace/'.agents/skills'; skills.mkdir(parents=True)
        (skills/'programming-tutor').symlink_to(ROOT/'skills/programming-tutor', target_is_directory=True)
    installed = response_format in tutor_modes.MODES
    hint = response_format == 'hint'
    tests = directory/'test_solution.py'
    if not hint:
        tests.write_text(test_source(case))
    runner = EvaluationRun(config, identity, directory, max_case_requests=budget)
    row = {'number':case['number'], 'status':'running', 'attempts':[], 'skill':skill,
           'response_format':response_format}
    save(directory/'result.json', row)
    chat_answer = installed or response_format in ('inline', 'solve')
    if installed:
        prompt = tutor_modes.prompt_for(response_format, tutor_modes.question(case))
    elif response_format == 'solve':
        prompt = solve_prompt(case)
    elif response_format == 'inline':
        prompt = inline_prompt(case, skill=skill)
    else:
        prompt = contract_prompt(case, workspace, skill=skill)
    session = None
    for attempt in range(1 if hint else revisions+1):
        timing = tutor_modes.CommittedText()
        phase = directory/f'attempt-{attempt}'; phase.mkdir(mode=0o700)
        (phase/'prompt.txt').write_text(prompt)
        with (phase/'events.jsonl').open('w') as log:
            def recorded_launch(config, **kwargs):
                if installed and session is None:
                    kwargs['thread_settings'] = tutor_modes.thread_policy(response_format, overrides)
                observer = kwargs.pop('output')
                def output(channel, line):
                    observer(channel, line)
                    try:
                        event = json.loads(line)
                    except ValueError:
                        event = {}
                    if not isinstance(event, dict):
                        event = {}
                    if channel == 'stdout':
                        timing.observe(event, time.monotonic() - started)
                    # Capture substantive native events; per-token diagnostic
                    # snapshots are retained by TurnCapture, not duplicated here.
                    if event.get('type') not in ('qode_progress','qode_diagnostics','qode_stream'):
                        log.write(json.dumps({'channel':channel,'line':line})+'\n'); log.flush()
                return launch(config, output=output, **kwargs)
            runner.launcher = recorded_launch
            started = time.monotonic()
            capture, code, metrics = runner.turn(prompt, workspace, directory/'native-state', session=session)
            native_seconds = time.monotonic() - started
        session = capture.session
        (phase/'answer.txt').write_text(capture.final_text)
        candidate = workspace/'solution.py'
        grade = None if hint else {'status':'failed','reason':'solution.py was not produced'}
        if chat_answer and not hint:
            candidate = phase/'returned.py'
            source, extraction = select_candidate(capture.final_text, case, allow_plain=installed)
            if source is None:
                grade['reason'] = extraction
            else:
                with candidate.open('x') as stream:
                    stream.write(source)
        if not hint and candidate.exists():
            grade = check_python(candidate, tests)
            if grade.get('candidate_sha256'):
                frozen = _read(candidate)
                if hashlib.sha256(frozen).hexdigest() != grade['candidate_sha256']:
                    grade = {'status':'unavailable','reason':'candidate changed after grading'}
                else:
                    (phase/'solution.py').write_bytes(frozen)
        failed_exchange = any(r.get('confirmed') is not True or type(r.get('status')) is not int
                              or not 200 <= r['status'] < 300 for r in metrics['requests'])
        infrastructure = capture.infrastructure_error
        if failed_exchange:
            infrastructure = infrastructure or 'provider exchange unconfirmed or failed'
        if grade and grade['status'] == 'unavailable':
            infrastructure = infrastructure or 'independent sandbox unavailable'
        detail = {'exit_code':code, 'final_seen':capture.final_seen, 'session':session,
                  'elapsed_seconds':time.monotonic()-started, 'grade':grade,
                  'first_visible_seconds':timing.first_visible(capture.final_text),
                  'total_seconds':native_seconds,
                  'infrastructure_error':infrastructure, 'request_budget_exhausted':capture.request_budget_exhausted,
                  'tools_completed':capture.tools_completed, 'tools_failed':capture.tools_failed,
                  'denied':capture.denied, 'approvals':capture.approvals,
                  'diagnostics':capture.snapshot, 'metrics':metrics}
        if chat_answer and not hint:
            detail['code_selection'] = extraction
        completed = capture.final_seen and bool(capture.final_text.strip()) and code == 0
        if infrastructure:
            row['status'] = 'infrastructure-error'
        elif hint:
            row['status'] = 'review-pending' if completed else 'failed'
        else:
            row['status'] = 'passed' if grade['status']=='passed' and capture.final_seen and code==0 else 'failed'
        if installed:
            detail['manual_review'] = 'pending' if completed else 'no completed answer'
            row['manual_review'] = detail['manual_review']
        if (feedback_mode == 'counterexample' and not hint and attempt < revisions and row['status'] == 'failed'
                and not capture.request_budget_exhausted):
            detail.update(failure_evidence(case, phase/'solution.py', tests, grade))
        save(phase/'result.json', detail)
        row['attempts'].append(detail)
        save(directory/'result.json', row)
        print(json.dumps({'number':case['number'],'attempt':attempt,'status':row['status'],
                          'seconds':round(detail['elapsed_seconds'],1),'tests':grade.get('tests_run') if grade else None}),flush=True)
        if hint or row['status'] in ('passed','infrastructure-error') or capture.request_budget_exhausted:
            break
        feedback = (feedback_text(grade, repair_evidence(detail)) if feedback_mode == 'counterexample'
                    else str(grade.get('reason') or grade.get('output',''))[-4500:])
        if feedback_mode == 'counterexample' and not completed and response_format in ('solve', 'inline'):
            session = None
            prompt = restart_prompt(case)
            continue
        if installed:
            prompt = tutor_modes.prompt_for(response_format, 'Correct your last implementation using this independent '
                                           'contract feedback:\n' + feedback)
            continue
        prompt = ('Independent contract checks failed. ' +
                  ('Return the entire corrected implementation in ONE fenced python block. '
                   'Answer in chat without tools. ' if chat_answer else
                   'Correct solution.py and rerun relevant checks. ') +
                  'Explain the correction briefly. Independent feedback:\n' + feedback)
    row['first_attempt_passed'] = None if hint else bool(
        row['attempts'] and row['attempts'][0]['grade']['status']=='passed'
        and row['attempts'][0]['final_seen'] and row['attempts'][0]['exit_code']==0)
    save(directory/'result.json', row)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute-live', action='store_true')
    parser.add_argument('--output', required=True)
    parser.add_argument('--ids', help='Comma-separated numeric problem IDs; default all 150')
    parser.add_argument('--without-skill', action='store_true')
    parser.add_argument('--feedback', choices=('legacy','counterexample'), default='legacy',
                        help='Revision feedback. Counterexample replays the first eligible contract mismatch.')
    parser.add_argument('--max-case-requests', type=int, default=16)
    parser.add_argument('--revisions', type=int, choices=(0,1,2), help='Defaults to zero for real tutor modes and one otherwise')
    parser.add_argument('--max-output-tokens', type=int, help='Defaults to the saved output allowance for real tutor modes and 3072 otherwise')
    parser.add_argument('--expected-model-key', help='Optionally require this exact loaded model key')
    parser.add_argument('--temperature', type=float, help='Per-run override from 0 through 2')
    parser.add_argument('--response-format', choices=('inline','workspace','solve',*tutor_modes.MODES), default='workspace')
    parser.add_argument('--reasoning-effort', choices=('auto','off','on','low','medium','xhigh'))
    args = parser.parse_args()
    installed = args.response_format in tutor_modes.MODES
    ids = args.ids.split(',') if args.ids else list(CASES)
    revisions = (0 if installed else 1) if args.revisions is None else args.revisions
    overrides = {key: value for key, value in vars(args).items() if value is not None
                 and key in ('temperature', 'max_output_tokens', 'reasoning_effort')}
    if len(set(ids)) != len(ids) or any(x not in CASES for x in ids):
        parser.error('IDs must be unique members of the fixed suite')
    min_output = 1 if installed else 512
    invalid_output = args.max_output_tokens is not None and not min_output <= args.max_output_tokens <= 8192
    if not 1 <= args.max_case_requests <= 256 or invalid_output:
        parser.error('Invalid finite request or output-token budget')
    if args.temperature is not None and not 0 <= args.temperature <= 2:
        parser.error('Temperature must be a finite number from 0 through 2')
    if not args.execute_live:
        preview = {'problems':len(ids),'suite_sha256':suite_hash(), 'skill':not args.without_skill,
                   'model_requests':0,'response_format':args.response_format}
        if args.feedback != 'legacy':
            preview['feedback'] = args.feedback
        if installed and args.ids:
            preview['prompts'] = {n: tutor_modes.prompt_for(args.response_format, tutor_modes.question(CASES[n]))
                                  for n in ids}
        print(json.dumps(preview)); return 0
    output = Path(args.output).expanduser().absolute()
    if output.exists():
        parser.error('Output must be a new directory; prior evidence is never overwritten')
    output.mkdir(parents=True, mode=0o700)
    config = RuntimeConfig.from_env()
    os.environ['PATH'] = str(Path(config.model_service_node).parent)+os.pathsep+os.environ.get('PATH','')
    with _serial_evaluator(prepare_state_directory(config.state_dir)):
        observed = _model_identity(config)
        if args.expected_model_key is not None and observed['model_key'] != args.expected_model_key:
            raise ValueError('The requested model key is not the verified loaded model')
        effective = json.loads(json.dumps(observed))
        if not installed:
            effective['profile'].update(context_tokens=min(32768,observed['profile']['context_tokens']),
                                        max_output_tokens=args.max_output_tokens or 3072,
                                        tool_catalog='auto',tool_loading='lazy')
            effective['profile'].update(overrides)
        if args.response_format == 'solve':
            profile = effective['profile']
            profile['max_output_tokens'] = min(profile['max_output_tokens'], observed['profile']['max_output_tokens'])
            effective['profile'] = solve_thread_settings(profile, {})
        report = {'suite_sha256':suite_hash(),'skill_sha256':skill_hash(),
                  'observed_identity':observed,
                  'ids':ids,'status':'running','results':[],'response_format':args.response_format,
                  'limitations':['Finite development checks, not private LeetCode grading.',
                                 'Explanation quality requires separate review.',
                                 'This terminal run does not evaluate screenshot input.']}
        if args.feedback != 'legacy':
            report['feedback'] = args.feedback
        if installed:
            # Native model capabilities resolve each shared tutor policy at launch.
            # Actual outbound reasoning/output settings are in each attempt's request metrics.
            report['tutor_mode'] = args.response_format
            report['generation_overrides'] = overrides
            report['limitations'].append('Code checks do not score mode fidelity, teaching accuracy or hint quality.')
        else:
            report['effective_identity'] = effective
        save(output/'report.json',report)
        try:
            for number in ids:
                if _model_identity(config) != observed:
                    raise RuntimeError('Loaded identity or saved profile changed; evaluation stopped')
                if suite_hash() != report['suite_sha256'] or skill_hash() != report['skill_sha256']:
                    raise RuntimeError('Frozen suite or skill changed during evaluation')
                row = run_case(config,effective,CASES[number],output/number,
                               skill=not args.without_skill,budget=args.max_case_requests,revisions=revisions,
                               response_format=args.response_format, overrides=overrides, feedback_mode=args.feedback)
                report['results'].append(row); save(output/'report.json',report)
                if row['status']=='infrastructure-error':
                    raise RuntimeError('Infrastructure failed; no further problems were sent')
            report['identity_unchanged'] = _model_identity(config)==observed
            report['status'] = 'completed' if report['identity_unchanged'] else 'stopped'
        except (OSError,ValueError,RuntimeError,KeyboardInterrupt) as exc:
            report['status']='stopped'; report['stop_reason']=f'{type(exc).__name__}: {exc}'
            raise
        finally:
            report['not_tested']=[x for x in ids if x not in {r['number'] for r in report['results']}]
            save(output/'report.json',report)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
