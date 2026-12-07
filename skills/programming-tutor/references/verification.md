# Executable verification

Use a temporary workspace containing only the exercise code and its tests. The Qode
Python checker runs a frozen copy in Linux bubblewrap, with no network, a read-only
workspace, a temporary directory, and CPU, memory, output, and wall-clock bounds.
It exposes Python's standard library, not the user's home directory or installed packages.
An unavailable sandbox is an infrastructure failure, not evidence of a wrong solution.

Resolve the skill directory from the path of this SKILL.md. Its checker can run from any
exercise directory (replace <skill-directory> with that absolute path):

```sh
python3 <skill-directory>/scripts/check_python.py --candidate /absolute/path/solution.py --tests /absolute/path/test_solution.py
```

The tests use unittest, import solution, and must contain at least one test. The checker
reports the actual discovered test count and a completion receipt. Exit code zero without
that receipt does not pass. The receipt prevents accidental early-success exits; it does
not make a shared Python interpreter immune to deliberate test-framework manipulation.

For an exercise matching a known contract, the installed checker can grade the saved answer by problem ID.

```sh
qode-check-contract --candidate /absolute/path/solution.py --contract-case 76
```

Use the ID only after matching the learner's question and required interface. The checker can report one independently reproduced failing example or the name that prevented Python from importing the candidate. When `standard_import_repair.status` is `passed`, use its runnable source, name the imports that were added and retain the original grade separately. An algorithmic change requires a model-generated correction and a fresh check. For a failed result, `--repair-prompt edit` supplies the tested code and one reproduced diagnostic when available. For other problems, supply tests for the learner's actual contract with the general checker above.

For a line-by-line Python lesson, run one small known example through this same checker.
Add `--trace --watch left --watch right`, substituting up to four actual local variable
names. The default limit is 32 events. `before_line` shows values before the numbered
line executes. `return` records its returned value. Use the accompanying test receipt
to distinguish a passing example from a failing one. A truncated trace covers only
the recorded steps. Preserve the submitted code when explaining it.

Keep tests derived from the contract. Include a case that fails a plausible wrong
implementation. For a repaired bug, run the original counterexample again. For a faster
algorithm, compare to a simple independent implementation on small cases before scaling.

Validate the test inputs and expected answers too. If the contract promises exactly one
solution, count the valid solutions in each small fixture before using it. If several
answers or output orders are allowed, test the required property or normalize the order
instead of demanding an arbitrary reference answer. Distinguish a wrong implementation
from a wrong expected result or an input outside the promised domain. Correct a bad test
only after an independent trace or oracle establishes the error, and explain the change.

Report "passed these tests" with the count or types of checks. Do not report "proven
correct" solely from test success. Distinguish code that was executed, code manually
traced, an untested explanation, and a failure caused by missing tools or dependencies.

On a machine with local OCR, `qode tutor --image screenshot.png "Give me one hint."`
starts a normal tutor task from a local PNG or JPEG. Its input is a transcription.
Quote ambiguous symbols and ask the learner to confirm them. In the native web composer,
models advertising image input can inspect an attached screenshot directly.
