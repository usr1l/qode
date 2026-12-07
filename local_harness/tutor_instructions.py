"""Compact programming tutor prompts and new-chat generation limits."""
from functools import partial
import re

HINT_MAX_OUTPUT_TOKENS = 192
SOLVE_MAX_OUTPUT_TOKENS = 768


def teaching_prompt(question: str) -> str:
    """Give complete teaching by default and respect the learner's requested depth."""
    return (
        "Act as my programming tutor. Follow the form of help I actually request. If I ask for a hint, "
        "give one concrete clue and stop before revealing the solution. If I ask for just the answer, "
        "give only that answer. For a coding exercise with no narrower request, start with one complete "
        "runnable solution in the requested language and interface. Explain what each substantive line does "
        "and why it is needed, using brief inline comments or precise line references. Walk through one "
        "small valid example with the actual intermediate values and result. Explain why the method works "
        "and give its time and auxiliary space costs, defining inputs and qualifying expected or amortized "
        "bounds when applicable. For a conceptual or debugging question, answer the question directly, "
        "with steps appropriate to it. Include code only when it helps. Use the learner's language, code, "
        "and constraints. Report execution only if it occurred.\n\n" + question
    )


def answer_only_prompt(question: str) -> str:
    """Request only the deliverable. A model can still emit extra prose."""
    return (question + "\n\n" +
        "Return only the requested deliverable. For a single-file coding exercise your entire reply must "
        "be one fenced source block implementing exactly the required interface. End immediately at its "
        "closing fence. Include any required imports and helper types inside it. Leave demonstrations, "
        "tests, printouts, and complexity notes out unless requested. For any other question give only "
        "the result in the format requested."
    )


def concise_hint_prompt(question: str) -> str:
    """Ask for one prediction or comparison that leaves the solution to the learner."""
    return (
        'I am practicing and want to work out the answer myself. Reply with exactly one question, at most 32 words. '
        'Give a tiny example from my problem and ask about one specific observation, such as information I wish I had. '
        'A first hint must leave the choice of data structure and algorithm to me. Only name a technique if I introduced it. '
        'Keep the answer, algorithm, recurrence, fix, and next move out of your question. Stop at the question mark. '
        'Do not call tools.\n\n' + question
    )


def line_step_prompt(question: str, mode: str) -> str:
    """Use the learner's current cursor for one hint or one source line."""
    instructions = {
        'next-line-hint': 'Help me discover what belongs at this cursor. Give me one concrete clue in ordinary language.',
        'next-line': 'Return exactly one physical source line inside a single fenced code block. '
                     'Preserve indentation and use the existing names and language. Stop there. '
                     'Do not compress multiple statements onto that line.',
    }[mode]
    action = 'Next line hint.' if mode == 'next-line-hint' else 'Next line.'
    return ('Programming tutor: ' + action + '\n' + instructions + '\n\n' + question + '\n\n' + instructions +
            ' Continue the latest partial code at its cursor or end. '
            'After a clue, reveal exactly the line that clue described. After a reveal, continue after it. '
            'In Python a prefix ending with a colon needs its first indented statement. Honor specified return types. '
            'New code supplied by the learner takes precedence. If the exercise or insertion point is '
            'unclear, ask one short clarification instead. If the solution is complete, say so. '
            'Answer directly without tools.')


def requested_line_step(text: str):
    """Recognize a standalone tutor action without matching source code or quoted phrases."""
    match = re.fullmatch(r'(?:please\s+)?(?:(?:give|show) me (?:a |the )?)?next[- ]line'
                         r'(?P<hint>[- ]hint)?(?:\s+please)?[.!?]?', text.strip(), re.IGNORECASE)
    if match:
        return 'next-line-hint' if match['hint'] else 'next-line'
    return None


def concise_solution_prompt(question: str) -> str:
    """Ask for the implementation first so a verbose preamble cannot displace it."""
    return (
        question + '\n\nGive a concise worked solution. Follow the requested language, interface, '
        'and constraints. Use Python if the language is unspecified. Start your answer with one '
        'complete runnable implementation in a single code block, before any explanation. '
        'Then trace the important state on one small example. Explain why it works. When relevant, '
        'say in one sentence what work the approach saves versus a simple baseline. Give time and '
        'auxiliary space, qualifying expected or amortized bounds and their assumptions. Aim for at most '
        '100 words besides code. Omit repeated pseudocode, extra implementations, and a recap. '
        'Answer directly without tool calls or claims of execution.'
    )


def _compact_thread_settings(defaults, reasoning, *, ceiling=None):
    """Disable supported reasoning for one chat, optionally limiting output."""
    settings = dict(defaults)
    if ceiling is not None:
        settings.update(max_output_tokens=min(defaults['max_output_tokens'], ceiling),
                        tool_catalog='auto', tool_loading='lazy')
    limit = settings['max_output_tokens']
    if any(option['value'] == 'off' for option in reasoning.get('options', [])):
        settings['reasoning_effort'] = 'off'
    if 'reasoning_budget_tokens' in settings:
        if settings.get('reasoning_effort') in ('on', 'medium') and limit > 1:
            settings['reasoning_budget_tokens'] = min(settings['reasoning_budget_tokens'], limit - 1)
        else:
            settings.pop('reasoning_budget_tokens')
    return settings


answer_thread_settings = _compact_thread_settings
hint_thread_settings = partial(_compact_thread_settings, ceiling=HINT_MAX_OUTPUT_TOKENS)
solve_thread_settings = partial(_compact_thread_settings, ceiling=SOLVE_MAX_OUTPUT_TOKENS)


def interactive_tutor_prompt(question: str, mode: str) -> str:
    """Introduce the tutor on the first real learner turn of a native conversation."""
    if mode in ('next-line-hint', 'next-line'):
        return line_step_prompt(question, mode)
    initial = {'full': teaching_prompt, 'answer': answer_only_prompt, 'hint': concise_hint_prompt}[mode]
    return (
        "Be my programming tutor throughout this conversation. Use the same exercise, code, and "
        "my earlier attempts when I follow up. If I ask for another hint, give one new, slightly "
        "more specific clue based on our previous exchange. Leave the solution for me to discover. "
        "The instructions below set my starting response style. If I later request a different "
        "depth, follow my latest request. A full worked solution should explain the substantive "
        "lines and why they are needed, trace a valid example, and give time and auxiliary space.\n\n"
        + initial(question)
    )


def _turn_overrides(policy, settings, reasoning):
    """Change only generation values for this native launch; leave the stored chat untouched."""
    adjusted = policy(settings, reasoning)
    return {key: adjusted[key] for key in ('max_output_tokens', 'reasoning_effort', 'reasoning_budget_tokens')
            if key in adjusted and adjusted[key] != settings.get(key)}


hint_turn_overrides = partial(_turn_overrides, hint_thread_settings)
answer_turn_overrides = partial(_turn_overrides, answer_thread_settings)


def interactive_full_requested(question: str) -> bool:
    """A request for a worked lesson takes precedence over an interactive opening mode."""
    text = question.casefold().replace("’", "'")
    text = re.sub(r"\b(?:without (?:showing|giving|revealing)|(?:do not|don't) (?:want|give|show|reveal|explain)|no) "
                  r"(?:me )?(?:(?:a|the|any|full|detailed|worked|complete) )*(?:solution|explanation|lesson)\b",
                  "", text)
    return bool(re.search(r"\b(?:full|detailed|worked) (?:solution|explanation|lesson)\b|"
                          r"\b(?:step[- ]by[- ]step|walk me through|explain (?:each|every) (?:line|step))\b", text))


def interactive_hint_requested(question: str, *, initial_hint=False) -> bool:
    """Recognize an explicit hint request; keep ambiguous turns at normal capacity."""
    text = question.casefold().replace("’", "'")
    # These clauses forbid revealing the answer while still permitting a hint.
    text = re.sub(r"\b(?:without (?:giving|showing|revealing)|(?:do not|don't) (?:give|show|reveal)) "
                  r"(?:me )?(?:(?:the|a|full|complete|final) )*(?:solution|answer|fix|code)\b", "", text)
    if re.search(r"\b(?:no|without|skip|avoid|stop|do not (?:want|need|give)|don't (?:want|need|give)|not)"
                 r"(?:\s+(?:me|any|another|more|a|one|giving))*\s+hints?\b", text):
        return False
    if re.search(r"\b(?:full|complete|worked|finished) (?:answer|solution|implementation|fix|code)\b|"
                 r"\b(?:give|show|write|return|provide|explain) (?:me )?(?:the |a |my )?"
                 r"(?:answer|solution|code|fix|implementation|each line|every line)\b|"
                 r"\b(?:answer only|solve (?:it|this|the problem))\b|"
                 r"\bhint\b[^.!?;\n]{0,35}\b(?:and|or|then)\b[^.!?;\n]{0,30}\b"
                 r"(?:answer|solution|implementation|fix|code|explanation)\b", text):
        return False
    if initial_hint:
        return True
    return bool(re.search(r"(?:^|[.;!?\n]\s*)(?:please[ ,]+)?"
                          r"(?:(?:(?:can|could|would|will) you )?(?:give|offer|show) me |"
                          r"(?:can|could|may) I (?:have|get) )?(?:one more|another|a|one|the next) "
                          r"(?:small |short )?hint\b(?:[.,;!?\s]*$|[.,;!?]|\s+(?:please|for|to|about)\b)",
                          text, re.IGNORECASE))


def followup_hint_prompt(question: str) -> str:
    return (question + "\n\nUse my latest observation and our previous hint. Ask one short question about a "
            "different concrete next check. Do not repeat the earlier clue or give the general solution.")
