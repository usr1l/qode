# Programming tutor

For a programming exercise, the tutor gives one runnable solution first. It
explains each substantive line and why it is needed, traces a small valid input,
and gives time and auxiliary space costs. A conceptual or debugging question
gets an explanation focused on that question. A narrower request such as
“give me one hint” takes precedence over the default lesson.

```sh
qode tutor "Teach me Two Sum in Python."
qode tutor --answer "What is the time complexity of binary search in a sorted array?"
qode tutor --hint "My Two Sum solution uses nested loops. What should I notice?"
qode tutor --image ./attempt.png
qode tutor --image ./attempt.png "Does my stack handle an unmatched closing bracket?"
```

Use `--answer` for the code or direct conceptual result. Use `--hint` for one
short clue. The default lesson and answer-only mode use the current model's
normal output capacity and temperature. The default lesson keeps the model's
reasoning preference. Answer-only disables extended reasoning for that chat
when the model supports it. Weaker models can still append extra prose. Hint
mode uses at most 192 output tokens and disables supported extended reasoning.
`--solve` remains available for a compact worked solution, a short trace, and
complexity, with a 768-token ceiling. Both ceilings respect lower existing
limits and leave saved model profiles intact. A ceiling can cut an answer short.
All modes accept `--image`; a screenshot sent on its own receives the full
default lesson.

For one exercise, `qode tutor --hint --fast "What changes when I read a key?"`
sends the question and the trusted programming-tutor skill in one tool-free
prediction. You can include `--image` to transcribe a screenshot first or
`--json` to receive native events. In one matched LRU hint trial on Qwen
3.8 27B Q4 with a 12,288-token context, this policy met all three hint criteria
and finished in 30.75 seconds. The ordinary hint met two criteria and finished
in 53.25 seconds. These times describe one question on one model.

Type `/next-line` in the web composer to see the two Programming Tutor actions. **Next line hint** gives one plain-language clue. **Next line** reveals a single source line with its indentation. In an interactive terminal tutor use `/next-line-hint` and `/next-line`, optionally followed by your current snippet. You can also type “next line” after a hint. A clue keeps the same cursor. A reveal advances it, and pasting an updated snippet replaces the previous position. If no snippet or insertion point is clear, the tutor can ask for one. For a one-shot question, use `qode tutor --next-line-hint --image ./attempt.png` or `qode tutor --next-line --image ./attempt.png`. The short actions buffer the model reply before displaying it. If Qode cannot isolate the requested output, it says so.

If Qode cannot produce a usable next-line hint from a screenshot, paste the two lines around your cursor with their indentation. OCR may split assignments or miss operators.

For fenced Python, a next-line hint can use facts derived by parsing the supplied prefix. Qode can identify which side of an if/else was reached, what a failed guard implies, and whether a local tracking collection has only been read. A literal mapping can illustrate a condition using values already in the snippet. These are static observations. The model writes the hint, and Qode filters the visible reply for code. A general first hint asks for an observation about the problem and leaves the choice of technique to the learner.

For follow-ups, start `qode tutor`, `qode tutor --hint`, or `qode tutor --answer`
without a question. The terminal waits for your exercise. In a hint session,
ask “Give me another hint,” then “Now show the full solution.” Qode keeps the
exercise and replies in the same native conversation. Interactive hints normally
use the active model’s ordinary generation settings and previous conversation. In four scored hints on the local 9B Distill model,
this policy met all teaching criteria on two. A shorter 192-token mode with
reasoning disabled met them on none. For a deliberately faster turn, use
`/hint --fast`, optionally followed by your latest observation. This applies
the short ceiling and disables supported extended reasoning for that turn only.
An explicit `/answer` disables supported extended reasoning while retaining
normal output capacity. Full requests use ordinary settings.
The native conversation and its saved preferences remain available throughout.

When stdin, stdout, and stderr are terminals, a one-shot tutor command displays
answer text as it arrives and labels discarded drafts. Redirected output retains
the native final answer. `--json` retains the native event stream.

Ordinary terminal and web chats can also invoke the installed skill by name.
Use the native web attachment with a vision model for the original pixels. The
CLI screenshot option transcribes PNG and JPEG locally using Tesseract or Windows
OCR under WSL. OCR can lose brackets, indentation, and text column order. Include
the exact code when a disputed character affects the answer.

## Install in a Qode checkout

From the checkout that contains `skills/programming-tutor`, run the following
in Ubuntu. The link keeps the checker and its shared Qode Python code together.
Keep this checkout at the same path while the link is installed.

```sh
skill_root="$(python3 -c 'from pathlib import Path; from local_harness.config import RuntimeConfig; print(Path(RuntimeConfig.from_env().state_dir).expanduser() / "deepseek" / "skills")')"
mkdir -p "$skill_root"
ln -sT "$PWD/skills/programming-tutor" "$skill_root/programming-tutor"
qode skills check programming-tutor
```

An existing destination causes `ln` to stop. Use `readlink -f` to check where an
existing installation points. Qode discovers the user skill from any workspace.
The filesystem check reports where it found the skill, executables, and helper.
Native tool access depends on the session and its permissions.

## Check a Python answer

Save the submitted code and independent unittest checks as separate files. The
tests should import `solution`. Run the checker from this checkout:

```sh
python3 scripts/check_program.py --candidate ./solution.py --tests ./test_solution.py
```

It copies both files to a private temporary directory and runs them through
Linux bubblewrap with a read-only workspace, no network access, and bounded CPU,
memory, output, and elapsed time. It records the tested files' hashes and a test
completion receipt. Tests and candidate share a Python interpreter. This design
catches accidental early exits and provides finite behavioral checks.

To see how a submitted Python file handled a small example, pass a unittest file for
that example and name the locals to display.

```sh
python3 scripts/check_program.py --candidate solution.py --tests test_example.py --trace --watch left --watch right
```

In a tutor chat with those files available, ask `Trace solution.py with test_example.py and explain each executed line.`

Each line event shows values immediately before that source line executes. The trace
and test result refer to the same frozen file. The JSON includes its SHA-256 and
indicates whether the event limit cut the trace short.

To ask a tutor for a concrete failing example from this corpus, give it a saved Python answer and the exercise ID. This command runs locally with no model call.

```sh
python3 scripts/check_contract.py --contract-case 76 --candidate ./solution.py
```

To make the checker available by name from any workspace, run `chmod u+x scripts/check_contract.py` and `ln -sT "$PWD/scripts/check_contract.py" "$HOME/.local/bin/qode-check-contract"` once from this checkout. In Ubuntu you can then run `qode-check-contract --contract-case 76 --candidate ./solution.py` or ask a Qode tutor with shell access to use that command.

The JSON gives the original code grade and an optional `counterexample`. For example, the Minimum Window replay can report that `minWindow("a","aa")` returned `"a"` when the frozen check expected `""`. Use the ordinary `--tests` checker for your own unittest files.

## Reproduce a benchmark

The versioned [catalog](../benchmarks/programming/catalog.json) records the
[NeetCode 150](https://neetcode.io/practice/practice/neetcode150) snapshot used.
The Python corpus contains 150 original paraphrased contracts and 1,240 checks,
including small generated inputs with expected answers computed independently.
Return-order equivalence, mutable data structures, ties, and index conventions
are specified per exercise. The suite measures a familiar public development
set. Review complexity, explanations, and performance on novel variants separately.

Preview the actual full lesson, answer-only, or hint prompt for selected IDs without loading a model or creating files.

```sh
python3 benchmarks/programming/run.py --ids 1,146,76 --response-format hint --output ~/outputs/tutor-preview
```

With your chosen model already loaded, compare the same problems across the three modes in independent chats.

```sh
for mode in full answer hint; do
    python3 benchmarks/programming/run.py --execute-live --ids 1,146,76 \
        --response-format "$mode" --output "$HOME/outputs/tutor-$mode" || break
done
```

Each mode uses the corresponding installed tutor prompt and native per-chat settings. Full lessons inherit the saved profile. Answer-only disables extended reasoning when supported. Hints also cap output at 192 tokens or the lower saved allowance. For a production comparison, leave the optional generation overrides unset. Each format starts with zero revisions. Hints always stop after one response.

Each [attempt](../benchmarks/programming/run.py) saves the exact prompt, final text and result. `first_visible_seconds` measures the first nonblank delta from the stream that committed the delivered answer. It is null when that observation is missing. `total_seconds` measures the whole native turn and excludes the independent judge. Full and answer-only results grade returned code on the frozen checks. Read the answer to assess output format, explanations, traces, and claims about complexity. A completed hint is marked `review-pending`. Check whether it offers a correct, actionable clue and leaves the decisive step to the learner.

To reproduce the compact worked-solution benchmark, use the following flags.

```sh
python3 benchmarks/programming/run.py --response-format solve --output ~/outputs/tutor-preview
python3 benchmarks/programming/run.py --execute-live --ids 1,146,76 \
    --response-format solve --max-case-requests 8 --revisions 1 \
    --max-output-tokens 768 --temperature 0.1 --reasoning-effort off \
    --expected-model-key qwen3.8-9b-distill --output ~/outputs/tutor-three
```

Select a model with Qode first. The runner verifies the single loaded instance before sending a problem. Use `--expected-model-key` to require an exact match, or omit it to use the verified instance. The example reproduces the Distill run’s prompt, token ceiling, temperature, and reasoning setting. Each live run needs a new output directory. Omit `--ids` for all 150.

Solve mode uses the same code-first prompt as `qode tutor --solve`, with at most 768 output tokens or the model’s lower saved limit. Inline mode supplies the full skill instructions and grades code returned in chat. Workspace mode asks the agent to create a file and run its own checks, then grades the file independently. The solve, inline and workspace formats default to one revision after feedback. Inspect `report.json` and each attempt’s answer and grade to compare first answers with revisions.

To include one concrete failure in the next model revision, add `--feedback counterexample` with at least one revision.

```sh
python3 benchmarks/programming/run.py --execute-live --ids 146,76 --response-format solve \
    --revisions 1 --feedback counterexample --output ~/outputs/tutor-counterexamples
```

The runner selects the first failed frozen check and repeats it with the same candidate bytes in a separate sandbox. For a stateful exercise it reports the constructor and operations through the first mismatch. For an ordinary equality check it reports the call, actual return and expected return. The replay must produce the same assertion as the primary run. Each evidence record carries the candidate, original tests, diagnostic tests, and evidence SHA-256 hashes, together with a validated sandbox completion receipt.

The equality and sorted-result adapters cover 109 exercises and 1,074 of the 1,240 frozen checks. They report sorted values for exercises that allow any output order. The 1,000-character example limit and 12-operation maximum can reduce coverage further. For supported runtime exceptions raised in submitted code, the checker replays one frozen input and confirms the exception type and source line in the sandbox. Stateful exceptions, unsupported comparators, mismatched files and inconsistent replays can receive a brief summary. The flag preserves the original judge and the first-attempt grade. Hints receive no code feedback.


For a persistent failure, run `qode-check-contract --contract-case 138 --candidate ./solution.py --repair-prompt`. The JSON field `repair_prompt` contains a self-contained request for a new implementation when the checker reproduces a failure. It includes one verified diagnostic and repair notes. Use `--repair-prompt edit` to include the submitted implementation for a targeted revision. The checker can also show reachable linked-list values and an observed invalid character order. For a reproducible missing standard-library name, it adds the matching import to a temporary copy and reruns the frozen tests. A passing copy appears in `standard_import_repair.source`, with its encoding, hash, imports and separate grade. The original submission keeps its own exit status. Passing code, fully import-repaired code and unverified failures yield a null prompt. The command checks code locally and sends zero model requests. Grade each new implementation before using its explanation.

With `--feedback counterexample`, an unfinished solve or inline benchmark turn can use its next allowed revision to start a fresh session. It receives the original exercise and a request for a complete implementation. A completed submission that fails a check can receive a targeted revision in the existing session.
