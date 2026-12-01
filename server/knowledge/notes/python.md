# Python

## Data model: mutability, references and copying

Everything in Python is an object, and variables are names bound to objects. Immutable types
(int, float, str, tuple, frozenset, bytes) cannot change after creation; "modifying" them makes
a new object. Mutable types (list, dict, set, most user classes) change in place, so two names
bound to the same list see each other's changes. `is` compares identity (same object); `==`
compares values.

Function arguments are passed by object reference ("call by sharing"): mutating a list argument
changes the caller's list, but rebinding the parameter does not. A classic bug is a mutable
default argument (`def f(items=[])`): the default list is created once and shared across calls;
use `None` and create the list inside. `copy.copy` makes a shallow copy (new outer container,
same inner objects); `copy.deepcopy` copies recursively. Hashable objects (immutable built-ins
and objects whose hash never changes) can be dict keys and set members.

## Built-in data structures and their costs

A list is a dynamic array: index access and append are O(1) (append amortised), but insert or
pop at the front is O(n); use collections.deque for queues. A dict is a hash table with O(1)
average get and set and preserves insertion order (since 3.7). A set gives O(1) average
membership tests, so `x in some_set` is far faster than `x in some_list` for large data. A
tuple is an immutable sequence, often used for fixed records and as dict keys.

The collections module adds Counter (frequency counts), defaultdict (default values for missing
keys), deque, and namedtuple. heapq implements a min-heap on a list, and bisect does binary
search on sorted lists. List, dict and set comprehensions are concise and usually faster than
equivalent loops; generator expressions produce items lazily without building the whole list.

## Functions, closures and decorators

Functions are first-class objects: they can be passed, returned and stored. *args collects
extra positional arguments into a tuple and **kwargs collects keyword arguments into a dict.
Name lookup follows the LEGB rule: Local, Enclosing, Global, Built-in. A closure is an inner
function that remembers variables from its enclosing scope even after the outer function
returns; `nonlocal` lets it rebind them.

A decorator is a function that takes a function and returns a new one, applied with
`@decorator`. Typical uses: logging, timing, caching (functools.lru_cache), retries,
authentication checks and route registration in web frameworks. functools.wraps preserves the
original function's name and docstring. Decorators with arguments are factories that return a
decorator.

## Iterators, generators and context managers

An iterable can produce an iterator (via `__iter__`), and an iterator returns items one at a
time via `__next__` until StopIteration. A generator function uses `yield` to produce values
lazily, keeping its local state between calls; this makes it memory-efficient for large files
or infinite streams, and generators can be chained into pipelines. `yield from` delegates to a
sub-generator.

A context manager defines setup and cleanup with `__enter__` and `__exit__`, used by the
`with` statement to guarantee resources such as files, locks or database transactions are
released even when an exception occurs. contextlib.contextmanager turns a generator into a
context manager.

## Object-oriented Python

`__init__` initialises a new instance; `self` is the instance passed explicitly. Class
attributes are shared by all instances, instance attributes belong to one object.
@staticmethod defines a function that needs neither class nor instance; @classmethod receives
the class and is used for alternative constructors; @property exposes a computed attribute
with attribute syntax. Dunder (magic) methods customise behaviour: `__repr__` and `__str__`,
`__eq__` and `__hash__`, `__len__`, `__getitem__`, `__iter__`, `__enter__`.

Python supports multiple inheritance and resolves methods using the MRO (C3 linearisation);
`super()` follows the MRO. dataclasses generate `__init__`, `__repr__` and `__eq__` for
data-holding classes, and `__slots__` reduces memory per instance by removing the per-object
dict. Name-mangled `__private` attributes discourage, but do not prevent, outside access.

## Concurrency: GIL, threads, processes and asyncio

CPython's global interpreter lock (GIL) lets only one thread execute Python bytecode at a time
in a process. Threads still help for I/O-bound work because the GIL is released while waiting
on network or disk. For CPU-bound work, use multiprocessing (separate processes, each with its
own GIL) or native extensions such as NumPy that release the GIL. Python 3.13 introduced an
optional free-threaded build without the GIL.

asyncio provides single-threaded concurrency with an event loop: `async def` defines a
coroutine and `await` yields control while waiting for I/O, so thousands of network operations
can overlap. Blocking calls (time.sleep, synchronous database drivers, heavy CPU work) inside a
coroutine freeze the whole event loop; run them in a thread with asyncio.to_thread or use async
libraries. FastAPI, httpx and asyncpg/psycopg async are built on this model.

## Memory management, exceptions and typing

CPython frees most objects through reference counting as soon as the count reaches zero; a
cyclic garbage collector handles reference cycles. Exceptions use try / except / else /
finally: `else` runs only if no exception occurred, and `finally` always runs. Catch specific
exceptions rather than a bare except, and use `raise ... from err` to keep the original cause.
Custom exceptions subclass Exception.

Type hints (PEP 484) document intent and let tools such as mypy catch bugs before running the
code; they are not enforced at runtime by default. Pydantic uses type hints to validate and
parse data at runtime, which is why FastAPI request bodies are validated automatically.
Virtual environments (venv, uv) isolate project dependencies, and a lock file pins exact
versions for reproducible installs.
