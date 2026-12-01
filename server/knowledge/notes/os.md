# Operating Systems

## Processes and threads

A process is a running program with its own virtual address space, open files and resources.
A thread is a unit of execution inside a process; threads of the same process share memory
and files but each has its own stack and registers. Creating and switching threads is cheaper
than processes, and sharing memory makes communication fast but requires synchronisation.

A process moves through states: new, ready (waiting for the CPU), running, waiting or blocked
(on I/O or an event), and terminated. The operating system tracks each process in a process
control block (PCB) holding its id, state, program counter, registers, memory information and
open files. A context switch saves the current PCB and loads another; it costs time and
pollutes CPU caches, which is why too many threads can slow a system down.

Inter-process communication (IPC) uses pipes, message queues, shared memory, sockets or
signals. In Unix, fork() creates a child process that is a copy of the parent (with
copy-on-write pages), and exec() replaces the program in the current process.

## CPU scheduling

The scheduler picks which ready process runs next. Goals include high CPU utilisation and
throughput, and low turnaround, waiting and response time. First-come first-served (FCFS) is
simple but short jobs wait behind long ones (convoy effect). Shortest job first (SJF) minimises
average waiting time but needs burst-length estimates and can starve long jobs; its preemptive
version is shortest remaining time first. Priority scheduling can starve low-priority work;
aging gradually raises the priority of waiting processes. Round robin gives each process a time
quantum in turn: good response time for interactive systems, but a quantum that is too small
causes many context switches. Multilevel feedback queues move processes between queues based on
their behaviour, favouring short interactive jobs. Linux uses the Completely Fair Scheduler,
which tracks virtual runtime to share CPU time fairly.

## Synchronisation: race conditions, mutexes and semaphores

A race condition occurs when the result depends on the timing of concurrent threads, such as
two threads incrementing a shared counter (read, add, write) and losing an update. The
critical section is code that touches shared data and must not run in parallel. A correct
solution needs mutual exclusion, progress and bounded waiting.

A mutex (lock) lets one thread enter the critical section at a time. A semaphore is a counter
with wait (P) and signal (V) operations: a binary semaphore behaves like a lock, and a counting
semaphore limits access to N identical resources (a connection pool). Condition variables let
threads sleep until a condition holds, always used with a mutex and rechecked in a loop
because of spurious wake-ups. Classic problems: producer-consumer (bounded buffer),
readers-writers and dining philosophers. Atomic operations such as compare-and-swap enable
lock-free data structures.

## Deadlock

A deadlock is a set of threads each waiting for a resource held by another, so none can
proceed. Four conditions must all hold (Coffman conditions): mutual exclusion, hold and wait,
no preemption, and circular wait. Prevention breaks one condition, most practically circular
wait by always acquiring locks in a fixed global order. Avoidance, such as the banker's
algorithm, only grants requests that keep the system in a safe state. Detection builds a
wait-for graph, looks for cycles, then recovers by aborting or preempting a process. Many
systems simply use timeouts. A livelock is when threads keep reacting to each other without
progress; starvation is when a thread never gets the resource it needs.

## Memory management and virtual memory

Virtual memory gives each process the illusion of a large, private, contiguous address space.
The memory management unit (MMU) translates virtual addresses to physical ones using page
tables. Memory is split into fixed-size pages (often 4 KB) mapped to physical frames, which
removes external fragmentation; internal fragmentation is the unused part of the last page. The
translation lookaside buffer (TLB) caches recent translations because a page-table walk is
slow.

When a process touches a page that is not in RAM, a page fault occurs and the OS loads the page
from disk, evicting another if memory is full. Replacement policies: FIFO (simple, suffers from
Belady's anomaly), optimal (evict the page used furthest in the future, a theoretical bound)
and LRU (least recently used, approximated in practice by the clock algorithm). Thrashing
happens when processes need more pages than fit in RAM, so the system spends its time paging
instead of working. Segmentation divides memory into logical segments (code, stack, heap) of
varying size.

## File systems and I/O

A file system organises data on disk into files and directories. In Unix-like systems an inode
stores a file's metadata (size, permissions, timestamps) and pointers to its data blocks;
directory entries map names to inode numbers, and hard links are extra names for the same
inode. Allocation methods: contiguous (fast, but fragments), linked (no fragmentation, slow
random access) and indexed (inode-style block pointers). Journaling file systems (ext4, NTFS)
write intended changes to a journal first so they can recover consistently after a crash.

I/O can be blocking or non-blocking. Interrupts let devices signal completion instead of the
CPU busy-polling, and DMA lets devices copy data to memory without the CPU. Event-driven
servers use I/O multiplexing (select, poll, epoll on Linux, IOCP on Windows) to handle
thousands of connections with few threads, which is how Node.js and Python asyncio work.

## Kernel, system calls and user mode

The kernel runs in privileged mode with full hardware access; applications run in user mode.
A system call (read, write, open, fork) is the controlled way to request a kernel service: it
switches to kernel mode, does the work and returns. A monolithic kernel (Linux) runs most
services in kernel space for speed; a microkernel keeps the kernel small and runs drivers and
services as user processes for isolation. Containers (Docker) share the host kernel and are
isolated with namespaces (process, network, mount views) and cgroups (CPU and memory limits),
whereas virtual machines run a full guest kernel on a hypervisor, which gives stronger
isolation at higher cost.
