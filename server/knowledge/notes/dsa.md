# Data Structures and Algorithms

## Big-O and complexity analysis

Big-O describes how the running time or memory of an algorithm grows as the input size n
grows, ignoring constants and lower-order terms. Common classes from fastest to slowest:
O(1) constant (array index, hash lookup on average), O(log n) logarithmic (binary search,
balanced BST operations), O(n) linear (one pass over an array), O(n log n) (efficient
comparison sorts such as merge sort and heap sort), O(n^2) quadratic (nested loops, bubble
sort), O(2^n) exponential (naive recursion over subsets) and O(n!) (all permutations).

Best, average and worst case can differ: quicksort is O(n log n) on average but O(n^2) in
the worst case when pivots are chosen badly. Amortised analysis averages the cost over a
sequence of operations: appending to a dynamic array is O(1) amortised even though an
occasional resize copies all n elements. Space complexity counts extra memory, including the
recursion stack: a recursive DFS on a path-shaped graph uses O(n) stack space.

In interviews, state the time and space complexity of your solution, explain where the cost
comes from (the loop, the sort, the recursion depth) and mention whether a better bound is
possible.

## Arrays, strings and two pointers

Arrays give O(1) random access and cache-friendly iteration, but inserting or deleting in the
middle costs O(n) because elements shift. Strings are usually immutable, so building a string
by repeated concatenation in a loop can be O(n^2); use a list and join instead.

The two-pointer technique uses two indices moving through the data, often from both ends of a
sorted array (pair with a target sum, reversing in place, removing duplicates) or at different
speeds (fast/slow pointers to detect a cycle in a linked list or find the middle). The sliding
window technique keeps a window [left, right] and expands or shrinks it while maintaining a
running state, solving problems like "longest substring without repeating characters" or
"minimum window containing all characters" in O(n) instead of O(n^2).

Prefix sums precompute cumulative totals so any subarray sum is a difference of two prefix
values in O(1). Combined with a hash map of seen prefix sums, they count subarrays with a
given sum in O(n).

## Hash tables

A hash table maps keys to values by hashing the key to a bucket index. Average lookup,
insert and delete are O(1); the worst case is O(n) when many keys collide. Collisions are
handled with chaining (each bucket holds a list) or open addressing (probe for the next free
slot: linear probing, quadratic probing, double hashing). The load factor (items / buckets)
triggers a resize, typically doubling and rehashing every key, which is O(n) but amortised
O(1) per insert.

Good hash functions spread keys uniformly. Keys must be immutable (or at least their hash must
not change while stored). Typical interview uses: counting frequencies, detecting duplicates,
two-sum in one pass, grouping anagrams by a sorted-letters key, and caching results
(memoisation). Python dict and set, Java HashMap and JavaScript Map are hash tables.

## Linked lists, stacks and queues

A singly linked list stores nodes with a value and a next pointer. Insert or delete at a known
node is O(1), but finding the k-th element is O(n) and there is no cache locality. Classic
problems: reverse a list iteratively with three pointers (prev, curr, next), detect a cycle
with Floyd's fast/slow pointers, merge two sorted lists, and find the intersection node.

A stack is last-in-first-out (push/pop at one end, O(1)). It models function calls, undo,
expression evaluation, balanced-parentheses checks and monotonic stacks ("next greater
element"). A queue is first-in-first-out (enqueue at the back, dequeue at the front) and
drives breadth-first search and task scheduling. A deque supports O(1) operations at both
ends and powers the sliding-window maximum. A priority queue (usually a binary heap) always
pops the smallest (or largest) item in O(log n).

## Trees, BSTs and heaps

A binary tree has nodes with up to two children. Traversals: preorder (node, left, right),
inorder (left, node, right), postorder (left, right, node) and level order (BFS with a queue).
Many tree problems are solved with recursion that returns information from subtrees, such as
height, diameter, or whether a subtree is balanced.

A binary search tree keeps left < node < right, so an inorder traversal returns sorted keys.
Search, insert and delete are O(h) where h is the height: O(log n) when balanced, O(n) when
degenerate (inserting sorted data). Self-balancing trees such as AVL and red-black trees keep
h = O(log n); databases use B-trees and B+ trees, which have many keys per node to reduce
disk reads.

A binary heap is a complete binary tree stored in an array where each parent is smaller (min
heap) than its children. Push and pop are O(log n), peek is O(1), and building a heap from n
items is O(n). Heaps solve "top k" problems, merge k sorted lists and run Dijkstra's
algorithm.

## Graphs, BFS and DFS

A graph has vertices and edges, directed or undirected, weighted or not. Store it as an
adjacency list (O(V + E) space, good for sparse graphs) or an adjacency matrix (O(V^2), O(1)
edge check). Breadth-first search explores level by level with a queue and finds the shortest
path in an unweighted graph. Depth-first search goes deep first using recursion or a stack and
is used for connected components, cycle detection and topological sort. Both run in O(V + E).

Topological sort orders a directed acyclic graph so every edge goes from earlier to later
(course prerequisites, build systems), using DFS finishing order or Kahn's algorithm with
in-degrees. Dijkstra's algorithm finds shortest paths with non-negative weights using a
priority queue in O((V + E) log V). Bellman-Ford handles negative weights in O(VE) and detects
negative cycles. Union-find (disjoint set union) with path compression and union by rank
answers connectivity queries in nearly O(1) and powers Kruskal's minimum spanning tree.

## Sorting and binary search

Merge sort splits the array, sorts both halves and merges them: O(n log n) always, O(n) extra
space, stable. Quicksort partitions around a pivot: O(n log n) average, O(n^2) worst case,
in place, not stable; random pivots make the worst case unlikely. Heap sort is O(n log n) in
place but not stable. Counting sort and radix sort beat O(n log n) for small integer ranges.
Python's sort (Timsort) is a stable hybrid of merge and insertion sort.

Binary search halves a sorted search space each step: O(log n). Beyond finding a value, it
finds boundaries (first index where a condition becomes true) and "binary search on the
answer": guess a value, check feasibility in O(n), and narrow the range, as in "minimum
capacity to ship packages within D days". Watch for off-by-one errors in the loop condition
and for integer overflow when computing the middle in fixed-width languages.

## Recursion, backtracking and dynamic programming

Recursion solves a problem through smaller instances of itself and needs a base case.
Backtracking builds candidates step by step and abandons a path as soon as it cannot lead to a
valid answer: subsets, permutations, N-queens, word search, Sudoku.

Dynamic programming applies when a problem has overlapping subproblems and optimal
substructure. Top-down memoisation caches recursive results; bottom-up tabulation fills a table
in dependency order and often allows space optimisation (keeping only the previous row).
Classic problems: Fibonacci, climbing stairs, coin change, longest common subsequence, edit
distance, 0/1 knapsack and longest increasing subsequence (O(n log n) with patience sorting).
To design a DP: define the state, write the recurrence, set base cases, choose the order of
computation, then read the answer from the table.
