# Complexity checks

O(n) describes an asymptotic upper bound as the input size n grows. It is not an exact
duration. Identify what n counts before comparing algorithms.

Sequential loops add their costs. Nested loops multiply only when each inner loop has
that many iterations for each outer iteration. Two pointers that each move forward at
most n times can take O(n) total even when written with a nested while loop.

Include sorting and library work. Python list slicing and copying take time and memory
proportional to the copied length. String concatenation may repeatedly copy prefixes.
A list membership test is linear; dictionary and set lookup have expected constant cost
under ordinary hashing assumptions. Removing a Python list's first element shifts items.

Recursion uses stack space. A balanced tree has logarithmic height; a skewed tree can
have linear height. A memoized recurrence costs the number of reachable states times
the work and transitions per state, with storage for cached states and active calls.

Separate output storage from auxiliary storage. Enumerating all subsets or permutations
requires output-sensitive time even if recursion overhead is small. Include the cost of
copying each returned item.

Amortized cost spreads occasional expensive operations across a sequence. Expected cost
depends on probability assumptions. Worst-case cost describes the largest valid input
cost. Name which claim is being made. Fixed 32-bit arithmetic and arbitrary-size Python
integers can lead to different cost models; state the chosen model when it matters.

Explain an optimization through the eliminated work and a preserved invariant, not just
by replacing one Big O label with another. Small timing tests can expose regressions but
do not establish a mathematical bound.
