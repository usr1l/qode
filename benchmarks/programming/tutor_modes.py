"""Run real tutor prompts and measure only text from the committed answer."""
import io

from local_harness.screenshot_ocr import tutor_prompt
from local_harness.tutor_instructions import answer_thread_settings, hint_thread_settings

from .fixtures import INTERFACES


MODES = ('full', 'answer', 'hint')


def question(case):
    interface = INTERFACES.get(case['number'])
    signature = ('Use class Solution with method ' + interface + '.' if interface else
                 'Use the exact classes and methods specified by the problem.')
    return case['statement'] + ' ' + signature + ' Use Python 3.'


def prompt_for(mode, text):
    return tutor_prompt(text, [], hint=mode == 'hint', answer=mode == 'answer')


def thread_policy(mode, overrides):
    policy = {'full': None, 'answer': answer_thread_settings, 'hint': hint_thread_settings}[mode]
    if not overrides:
        return policy

    def with_overrides(defaults, reasoning):
        configured = {**defaults, **overrides}
        configured['max_output_tokens'] = min(configured['max_output_tokens'], defaults['max_output_tokens'])
        if policy:
            return policy(configured, reasoning)
        # With no off option, this shared helper only reconciles an existing
        # reasoning budget after an explicit cap/effort change.
        return answer_thread_settings(configured, {})

    return with_overrides


class CommittedText:
    """Time the first visible delta only when its stream settles and matches final text."""

    def __init__(self):
        self.active = None
        self.committed = None

    def observe(self, event, elapsed):
        if event.get('type') != 'qode_stream':
            return
        attempt = event.get('attempt')
        if not isinstance(attempt, str) or not attempt:
            return
        phase = event.get('phase')
        if phase == 'start':
            self.active = attempt
            self.text = io.StringIO()
            self.first = None
        elif attempt == self.active and phase == 'delta':
            text = event.get('text')
            if not isinstance(text, str) or self.text.tell() + len(text) > 65536:
                self.active = None
                return
            self.text.write(text)
            if self.first is None and text.strip():
                self.first = elapsed
        elif attempt == self.active and phase == 'end':
            if event.get('committed') is True and self.first is not None:
                self.committed = (self.text.getvalue().strip(), self.first)
            self.active = None

    def first_visible(self, final_text):
        if self.committed and final_text.strip().startswith(self.committed[0]):
            return self.committed[1]
        return None
