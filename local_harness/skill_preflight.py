"""Read-only prerequisites for native skills; never execute a skill or a model."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from .deepseek_runtime import bundled_skill_directory, runtime_root
from .executables import DEEPSEEK_VERSION, default_deepseek_executable, linux_node
from .terminal_text import terminal_text

SCHEMA = 'qode.skill-preflight'
VERSION = 1
MAX_REQUIREMENTS = 64
MAX_SKILLS = 128
GROUPS = ('executables', 'files', 'tools', 'capabilities')
NAME = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*\Z')


def _name(name):
    if not isinstance(name, str) or len(name) > 256 or not NAME.fullmatch(name):
        raise ValueError('Choose a native kebab-case skill name.')
    return name


def _declarations(metadata):
    declaration = metadata.get('qode_preflight') if isinstance(metadata, dict) else None
    if declaration is None:
        return None
    if (not isinstance(declaration, dict) or type(declaration.get('version')) is not int
            or declaration['version'] != VERSION or set(declaration) - {'version', *GROUPS}):
        raise ValueError('Skill metadata.qode_preflight must use version 1 and supported requirement fields.')
    for group in GROUPS:
        if group not in declaration:
            continue
        values = declaration[group]
        if not isinstance(values, list) or len(values) > MAX_REQUIREMENTS:
            raise ValueError('Skill requirement lists must contain at most 64 entries.')
        seen = set()
        for value in values:
            if (not isinstance(value, str) or not value or len(value) > 512
                    or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in value)
                    or value in seen):
                raise ValueError('Skill requirements must be distinct bounded strings without controls.')
            if group == 'executables' and not re.fullmatch(r'[A-Za-z0-9_.+-]+', value):
                raise ValueError('Executable requirements use names only, without arguments or paths.')
            if group in ('tools', 'capabilities') and (len(value) > 128 or re.search(r'\s', value)):
                raise ValueError('Tool and capability IDs must be bounded names without whitespace.')
            if group == 'capabilities' and not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}', value):
                raise ValueError('Capability requirements must use evaluator v1 capability IDs.')
            if group == 'files' and (Path(value).is_absolute() or '..' in Path(value).parts):
                raise ValueError('Helper files must be relative paths contained in the skill directory.')
            seen.add(value)
    return declaration


def _tool_state(value):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) - {'registered', 'admitted', 'basis'}:
        raise ValueError('Invalid native tool observation.')
    for field in ('registered', 'admitted'):
        names = value.get(field)
        if names is not None and (not isinstance(names, list) or len(names) > 8192
                or any(not isinstance(name, str) or len(name) > 256 for name in names)):
            raise ValueError('Invalid native tool catalog.')
    return value


def _coverage(mode, complete):
    if mode not in ('filesystem-only', 'native-session') or type(complete) is not bool:
        raise ValueError('Invalid skill inspection coverage.')
    coverage = {'mode': mode, 'discovery_complete': complete,
                'skill_scripts_executed': False, 'model_requests': 0,
                'limitations': [
                    'Checks declared requirements only; undeclared dependencies and script behavior are untested.',
                    'Finding a tool or executable does not prove permission, usability or model competence.',
                ]}
    if mode == 'filesystem-only':
        coverage['limitations'].append(
            'Uses only the native filesystem provider and registry. Runtime, plugin, remote and preset-scoped '
            'skills and tool catalogs are not mounted; custom roots require explicit selection.')
    return coverage


def evaluate_skill_list(observation, *, mode='filesystem-only'):
    """Bounded winning native summaries, without prerequisite checks or bodies."""
    if not isinstance(observation, dict):
        raise ValueError('Invalid native skill list.')
    coverage = _coverage(mode, observation.get('complete'))
    skills = observation.get('skills')
    count = observation.get('discovered_count')
    if (not isinstance(skills, list) or len(skills) > MAX_SKILLS or type(count) is not int
            or not len(skills) <= count <= 2 ** 31 or type(observation.get('truncated')) is not bool
            or observation['truncated'] != (len(skills) < count)):
        raise ValueError('Invalid bounded native skill list.')
    entries, names = [], set()
    for summary in skills:
        if not isinstance(summary, dict):
            raise ValueError('Invalid native skill summary.')
        name = _name(summary.get('name'))
        if name in names:
            raise ValueError('Native winning skill names must be unique.')
        names.add(name)
        entry = {'name': name, 'prerequisites': 'unchecked'}
        for key, maximum in (('description', 1000), ('source', 256), ('provider', 256), ('path', 4096)):
            if key in summary:
                if not isinstance(summary[key], str) or len(summary[key]) > maximum:
                    raise ValueError('Invalid bounded native skill summary text.')
                entry[key] = summary[key]
        if 'invocation' in summary:
            invocation = summary['invocation']
            if not isinstance(invocation, dict) or any(type(invocation.get(key)) is not bool
                    for key in ('userInvocable', 'modelInvocable')):
                raise ValueError('Invalid native skill invocation policy.')
            entry['invocation'] = {key: invocation[key] for key in ('userInvocable', 'modelInvocable')}
        entries.append(entry)
    coverage.update(prerequisites='unchecked', definitions_loaded=False,
                    tool_permissions='not-exercised', current_model_identity='not-inspected')
    coverage['limitations'][0] = 'Listing reads native discovery summaries only; prerequisite declarations and dependencies remain unchecked.'
    return {'schema': 'qode.skill-list', 'version': VERSION,
            'status': 'listed' if observation['complete'] and not observation['truncated'] else 'limited',
            'skills': entries, 'discovered_count': count, 'returned_count': len(entries),
            'truncated': observation['truncated'], 'coverage': coverage,
            'warnings': [str(item)[:1000] for item in list(observation.get('warnings', ()))[:20]]}


def evaluate_skill(definition, *, name=None, tools=None, report_path=None, identity=None,
                   mode='filesystem-only', complete=True, warnings=()):
    """Shared terminal/web checks on a definition already resolved by DeepSeek.

    An absent declaration or unobserved tool registry never becomes a pass.
    Reports are read only when explicitly selected. Their schema and freshness
    decisions belong to capability_reports, not to this module.
    """
    coverage = _coverage(mode, complete)
    tools = _tool_state(tools)
    name = _name(name if name is not None else (definition or {}).get('name'))
    coverage.update({
        'tool_permissions': 'not-exercised', 'dependency_versions': 'not-exercised',
        'tool_admission_basis': tools.get('basis', 'not-inspected') if tools else 'not-inspected',
        'current_model_identity': ('provided' if isinstance(identity, dict) and all(key in identity
            for key in ('model_key', 'runtime_version', 'profile', 'load_settings')) else
            'partial' if identity is not None else 'not-inspected'),
    })
    result = {'schema': SCHEMA, 'version': VERSION, 'name': name, 'coverage': coverage,
              'warnings': [str(item)[:1000] for item in list(warnings)[:20]], 'checks': []}
    if definition is None:
        return {**result, 'status': 'not-found', 'skill': None}
    if not isinstance(definition, dict) or definition.get('name') != name:
        raise ValueError('Native skill identity changed during inspection.')
    invocation = definition.get('invocation')
    if not isinstance(invocation, dict) or any(type(invocation.get(key)) is not bool
            for key in ('userInvocable', 'modelInvocable')):
        raise ValueError('Native skill invocation policy is unavailable.')
    result['skill'] = {key: definition[key] for key in
                       ('name', 'description', 'source', 'provider', 'path', 'resourceBase', 'invocation')
                       if key in definition}
    checks = result['checks']
    for surface, field in (('user', 'userInvocable'), ('model', 'modelInvocable')):
        checks.append({'kind': 'invocation', 'name': surface,
                       'status': 'allowed' if invocation[field] else 'disabled'})
    try:
        declared = _declarations(definition.get('metadata'))
    except ValueError as exc:
        return {**result, 'status': 'invalid-metadata', 'declarations': 'invalid', 'error': str(exc)}
    result['declarations'] = 'undeclared' if declared is None else 'declared'
    if declared is None:
        checks.append({'kind': 'declarations', 'status': 'undeclared',
                       'reason': 'No versioned metadata.qode_preflight declaration.'})
        return {**result, 'status': 'limited'}
    base = definition.get('resourceBase') or {}
    directory = Path(base['path']).resolve() if base.get('kind') == 'directory' and isinstance(base.get('path'), str) else None
    report = None
    if report_path is not None:
        from .capability_reports import read_report
        report = read_report(report_path)
    for group in GROUPS:
        if group not in declared:
            checks.append({'kind': group, 'status': 'undeclared', 'reason': 'No declaration for this requirement type.'})
            continue
        if not declared[group]:
            checks.append({'kind': group, 'status': 'declared-empty'})
        for value in declared[group]:
            row = {'kind': group, 'name': value}
            if group == 'executables':
                executable = shutil.which(value)
                row.update(status='found' if executable else 'missing', path=executable)
            elif group == 'files':
                if directory is None:
                    row.update(status='not-inspected', reason='This native provider has no local directory resource base.')
                else:
                    target = (directory / value).resolve()
                    if not target.is_relative_to(directory):
                        row.update(status='invalid', reason='Helper symlink leaves the skill directory.')
                    else:
                        row['status'] = 'found' if target.is_file() and os.access(target, os.R_OK) else 'missing'
            elif group == 'tools':
                if tools is None or tools.get('registered') is None:
                    row.update(status='not-inspected', reason='Native scoped tool registry was not inspected.')
                elif value not in tools['registered']:
                    row['status'] = 'missing'
                elif tools.get('admitted') is None:
                    row.update(status='registered', reason='No admitted native request exists; next-request projection is untested.')
                elif tools.get('basis') == 'native-ptc-transport' and value not in tools['admitted']:
                    row.update(status='registered', reason='The native request exposes a PTC transport; nested SDK admission is untested.')
                elif value not in tools['admitted']:
                    row.update(status='deferred', reason='Registered but absent from the last admitted native request.')
                else:
                    row.update(status='available', reason='Present in the last admitted native request; permissions still apply.')
            else:
                if report is None:
                    row.update(status='not-tested', reason='No explicit evaluator report selected.')
                else:
                    from .capability_reports import capability_evidence, validate_capability_id
                    evidence = capability_evidence(report, validate_capability_id(value), identity=identity
                        if coverage['current_model_identity'] == 'provided' else None)
                    row.update(evidence)
                    if coverage['current_model_identity'] != 'provided' and row['status'] == 'passed':
                        row.update(status='not-tested', recorded_status='passed',
                                   reason='Report passed, but current model/profile/runtime and actual load settings were not fully inspected.')
            checks.append(row)
    failures = {'missing', 'invalid', 'failed', 'infrastructure-failure'}
    incomplete = {'undeclared', 'not-inspected', 'registered', 'deferred', 'stale', 'not-tested'}
    result['status'] = ('blocked' if any(row['status'] in failures for row in checks) else
                        'limited' if not complete or any(row['status'] in incomplete for row in checks) else 'checked')
    return result


def _filesystem_observation(config, *, name=None, workspace=None, custom_skill_dirs=(), limit=MAX_SKILLS):
    """Reuse watcher-free native parsing and precedence for list and check."""
    if type(limit) is not int or not 1 <= limit <= MAX_SKILLS:
        raise ValueError('Choose a skill list limit from 1 through 128.')
    executable = shutil.which(str(Path(config.executable).expanduser()))
    if executable is None and config.executable == 'dsh':
        executable = default_deepseek_executable()
    try:
        root = runtime_root(executable)
        package = root / '@deepseek-ai/dsh/package.json'
        if json.loads(package.read_text()).get('version') != DEEPSEEK_VERSION:
            raise ValueError('Skill inspection requires the pinned DeepSeek runtime.')
    except (OSError, TypeError) as exc:
        raise ValueError('Install the pinned DeepSeek runtime with qode harness configure before checking skills.') from exc
    script = Path(__file__).resolve().parents[1] / 'scripts/deepseek_runtime/skill-preflight/filesystem.mjs'
    request = {'action': 'check' if name is not None else 'list', 'limit': limit,
               'cwd': str(Path(workspace or os.getcwd()).resolve()),
               'dshHome': str(Path(config.state_dir) / 'deepseek'),
               'customSkillDirs': [str(Path(value).expanduser().resolve()) for value in custom_skill_dirs]}
    if name is not None:
        request['name'] = name
    if len(request['customSkillDirs']) > 32:
        raise ValueError('Select at most 32 additional skill roots.')
    try:
        completed = subprocess.run([linux_node(config.model_service_node), '--max-old-space-size=128',
            str(script), str(package)], input=json.dumps(request), capture_output=True, text=True, timeout=15,
            env={**os.environ, 'DSH_BUNDLED_SKILL_DIR': bundled_skill_directory()})
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Native filesystem skill inspection timed out. No skill script or model was run.') from exc
    if completed.returncode:
        raise ValueError('Cannot inspect native skills: ' + terminal_text(completed.stderr[-1200:]).strip())
    if len(completed.stdout.encode()) > 512 * 1024:
        raise ValueError('Native skill metadata exceeds the inspection limit.')
    try:
        observed = json.loads(completed.stdout)
    except (ValueError, RecursionError) as exc:
        raise ValueError('Native skills returned invalid inspection data.') from exc
    if not isinstance(observed, dict) or name is not None and observed.get('name') != name:
        raise ValueError('Native skill identity is unavailable.')
    return observed


def user_invocable_filesystem_skill(config, name, *, workspace):
    """Check a leading slash gesture without running prerequisites or model inference."""
    if len(name) > 256 or not NAME.fullmatch(name):
        return False
    try:
        observation = _filesystem_observation(config, name=name, workspace=workspace)
    except (OSError, ValueError):
        return False
    definition = observation.get('definition')
    return bool(definition and definition.get('invocation', {}).get('userInvocable') is True)


def list_skills(config, *, workspace=None, custom_skill_dirs=(), limit=MAX_SKILLS):
    """Offline discovery summaries only; no definition or dependency preflight."""
    return evaluate_skill_list(_filesystem_observation(config, workspace=workspace,
        custom_skill_dirs=custom_skill_dirs, limit=limit))


def check_skill(config, name, *, workspace=None, report_path=None, custom_skill_dirs=()):
    """Offline filesystem inspection through pinned native parsing and precedence."""
    name = _name(name)
    observed = _filesystem_observation(config, name=name, workspace=workspace, custom_skill_dirs=custom_skill_dirs)
    return evaluate_skill(observed.get('definition'), name=name, report_path=report_path,
                          complete=observed.get('complete'), warnings=observed.get('warnings', ()))


def format_skill_list(result):
    lines = [f"Skills: {result['returned_count']} of {result['discovered_count']} native winning entries",
             'Coverage: ' + result['coverage']['mode'] + '; prerequisites unchecked; no skill scripts or model requests.']
    for entry in result['skills']:
        invocation = entry.get('invocation')
        flags = ('; user invocation ' + ('enabled' if invocation['userInvocable'] else 'disabled')
                 + ', model invocation ' + ('enabled' if invocation['modelInvocable'] else 'disabled')) if invocation else ''
        lines.append(entry['name'] + ': ' + entry.get('description', '') + '; prerequisites unchecked' + flags)
    if result['truncated']:
        lines.append('List truncated at the bounded discovery limit. Select an explicit skill name to inspect it.')
    lines.extend(result['coverage']['limitations'])
    lines.extend('Native discovery warning: ' + warning for warning in result['warnings'])
    return terminal_text('\n'.join(lines))


def format_skill_check(result):
    """Plain text presentation for CLI and terminal without exposing instruction bodies."""
    lines = [f"Skill {result['name']}: {result['status']}",
             'Coverage: ' + result['coverage']['mode'] + '; no skill scripts or model requests.']
    skill = result.get('skill')
    if skill:
        lines.append('Provider: ' + skill.get('provider', 'unknown') + '; source: ' + skill.get('source', 'unknown'))
        if skill.get('path'):
            lines.append('Instructions: ' + skill['path'])
    if result.get('error'):
        lines.append(result['error'])
    for row in result['checks']:
        lines.append(row['kind'] + (': ' + row['name'] if 'name' in row else '') + ': ' + row['status']
                     + ('. ' + row['reason'] if row.get('reason') else ''))
    lines.extend(result['coverage']['limitations'])
    lines.extend('Native discovery warning: ' + warning for warning in result['warnings'])
    return terminal_text('\n'.join(lines))
