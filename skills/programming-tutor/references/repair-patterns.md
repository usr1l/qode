# Algorithm repair notes

Use the section whose assumptions match the exercise. For a worked repair, trace the failing transition and one adjacent case. For a hint, give the learner only the next observation they asked for.

## Copy nodes with cross-references

Build a mapping from each original node to a fresh instance of the supplied node type, initialized with its value. Give the null pointer a null mapping. The first traversal follows original next pointers and allocates every copy. The second traverses the originals again and assigns both pointers on each copy by translating the corresponding original targets through the map. Return the mapped head. This uses linear extra space and preserves all original links. Check a self-reference and a reference to a later node.

## Reverse a chain in complete groups

Keep a dummy node before the head and a pointer to the predecessor of the next group. From that predecessor take exactly k next steps. If the scan reaches null, return the dummy's next pointer. Save the kth node's successor as an exclusive boundary. Save the old first node. Start the reversal with the previous pointer at the boundary and the current pointer at the old first node. Until current equals the boundary, save current.next, reverse current.next, then advance previous and current. Link the predecessor to the kth node. The old first node is now the predecessor of the following group. The reversed group’s tail must still point to the saved boundary. On a three-node chain with k equal to two, check that the third original node remains reachable after reversing the first pair.

## Match many words along board paths

Build a trie of dictionaries keyed by letters. At a terminal node store the complete word under a distinct marker. A search call receives a cell and the parent trie node. Check bounds and look up the cell's letter in the parent before descending. If the child holds a terminal word, record that word. Mark the cell visited, search orthogonal neighbors with that child, then restore the cell. Starting a search at each cell finds words that share prefixes. A trie node can be both terminal and have children. The marker is metadata and must never be treated as a trie child.

## Query recent events by author

For a straightforward feed, append a pair of author and event ID to a single timeline on each post. Iterating the timeline backwards guarantees reverse chronological order. Filter by whether the author is the reader or a member of the reader's follow set. Append the event ID to the result and stop after ten matches or the end. Use directed follow sets. Every visible post is eligible, including several from the same author. Trace two posts by one author with different IDs, then interleave a third post by a second author. Author IDs and per-author sequence numbers cannot order the combined feed. If reads must avoid scanning the timeline, keep per-author histories and merge the latest visible entries using a heap.

## Reach two destinations through monotone edges

When many starting cells ask about two destination boundaries, reverse the traversal. Search once from the entire first boundary and once from the entire second boundary. Each search owns its own queue and visited set. In reverse flow a neighbor is reachable when its height is at least the current cell's height. Initialize each reached set with all the cells enqueued from that ocean, including both adjoining edges. A one-cell grid belongs to both sets before any edge is traversed. Return the intersection. Trace a plateau and a high cell next to a low boundary cell to check the comparison direction.

## Infer precedence from ordered strings

Initialize an empty adjacency set and zero indegree for every character in all words. For each adjacent pair, scan until the first differing position. Add the earlier character's edge to the later character only if new, increment the later indegree, then stop comparing that pair. If every compared character matches, reject a longer first word. Begin topological traversal with every vertex of indegree zero, including isolated characters. For each emitted vertex, decrement each outgoing neighbor once. A result shorter than the vertex count signals a cycle.

## Optimize an interval by choosing its last operation

For balloon bursting, pad the values with ones on the left and right. Define dp[left][right] as the optimum strictly between the surviving boundaries. Adjacent boundaries enclose nothing and score zero. Process boundary gaps from two up to and including the last possible gap. For each gap and every left with right = left + gap inside the array, try every middle strictly between them as the last burst. Its contribution is values[left] times values[middle] times values[right], plus dp[left][middle] and dp[middle][right]. The answer uses the two outermost boundaries. Check both a single enclosed item and two items.
