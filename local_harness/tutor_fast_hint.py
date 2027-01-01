"""Request-local native policy for explicit one-shot tutor hints."""
from hashlib import sha256
from pathlib import Path
from threading import Lock


class FastTutorHint:
    def __init__(self, prompt, native_home):
        bundled = Path(__file__).resolve().parents[1] / 'skills'
        for root in (bundled, native_home / 'skills'):
            path = root / 'programming-tutor' / 'SKILL.md'
            if path.is_file():
                self.skill_root = root
                self.skill_path = path.resolve()
                break
        else:
            raise ValueError('Fast tutor hints require the programming-tutor skill in Qode or its native skills directory.')
        self.prompt_hash = sha256(prompt.encode()).hexdigest()
        self._lock = Lock()
        self._sent = False

    def plugins(self, root, runtime_package):
        # Restrict the lookup to the trusted skill root for this launch. A
        # repository skill of the same name must never substitute its content.
        return [
            {'id': 'skill-filesystem', 'config': {'includeDefaultRoots': False,
                'bundledSkillDir': str(self.skill_root), 'watch': False}},
            {'insert': [{'id': 'qode-fast-tutor-hint', 'name': str(root / 'scripts/deepseek_runtime/fast-tutor-hint.mjs'),
                'config': {'runtimePackage': runtime_package, 'skillPath': str(self.skill_path),
                           'skillHash': sha256(self.skill_path.read_bytes()).hexdigest(), 'promptHash': self.prompt_hash}}]},
        ]

    def admit(self, payload):
        with self._lock:
            if self._sent or any(key in payload for key in ('tools', 'tool_choice', 'functions', 'function_call')):
                raise ValueError('Fast tutor hints allow one provider request with no tools.')
            self._sent = True
        return payload
