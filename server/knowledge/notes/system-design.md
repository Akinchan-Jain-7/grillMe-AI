# System Design Basics

## How to approach a system design interview

Start by clarifying requirements: functional (what users can do) and non-functional (scale,
latency, availability, consistency, cost). Estimate load with rough numbers: daily active
users, requests per second (1 million requests per day is about 12 per second on average, with
peaks several times higher), read/write ratio, and storage growth. Sketch the high-level design
(clients, load balancer, services, databases, caches, queues), define the main APIs and data
model, then deep-dive into the hardest parts and discuss bottlenecks, failure modes and
trade-offs. Say explicitly what you would do at 10x and 100x scale instead of over-building on
day one.

## Scaling: vertical, horizontal and stateless services

Vertical scaling adds CPU and memory to one machine: simple, but limited and a single point of
failure. Horizontal scaling adds more machines behind a load balancer, which requires stateless
application servers: session data and caches move to shared stores such as Redis, and uploaded
files move to object storage such as S3. Load balancers distribute traffic using round robin,
least connections or consistent hashing, run health checks to remove unhealthy instances, and
can terminate TLS. Autoscaling adds or removes instances based on CPU, latency or queue depth.

## Caching

Caching keeps frequently read data in fast storage to reduce latency and database load. Layers:
browser cache, CDN for static assets and media, application cache (Redis, Memcached), and the
database's own buffer cache. Cache-aside (lazy loading): read from the cache, on a miss read
from the database and populate the cache; this is the most common pattern. Write-through writes
to cache and database together; write-back writes to cache first and flushes later (fast but
risks loss).

The hard part is invalidation: use TTLs, delete keys on writes, or put a version number in the
key so a version bump invalidates everything at once. Watch for the thundering herd (many
requests miss at once when a hot key expires) and mitigate with request coalescing or staggered
TTLs. Eviction policies include LRU and LFU. A cache should fail open: if it is down, the
system is slower, not broken.

## Databases at scale

Start with a single relational database and good indexes; most applications never outgrow
this. Add read replicas for read-heavy workloads, accepting replication lag (read-your-own-writes
may need the primary). Use connection pooling (PgBouncer) so many app instances do not exhaust
database connections. Partition large tables by time or key. Shard (split data across
databases by a shard key such as user id) only when a single primary cannot handle writes;
choose a key that spreads load evenly and keeps related data together, and use consistent
hashing to limit data movement when adding shards. Denormalise or use specialised stores for
specific needs: search engines for full-text search, vector databases or pgvector for
semantic search, and time-series databases for metrics.

## Asynchronous processing and message queues

Slow or unreliable work (sending email, transcoding video, calling external APIs, generating
reports) should not block the user request. Put a job on a message queue (RabbitMQ, SQS, Redis
streams, Kafka) and let workers process it, then notify the user or let them poll. Queues
absorb traffic spikes, decouple services and allow independent scaling of workers. Consumers
should be idempotent because messages can be delivered more than once; use idempotency keys
and dead-letter queues for messages that keep failing. Kafka is a durable, partitioned log
suited to event streaming and replay; traditional queues delete messages once acknowledged.

## Reliability, consistency and the CAP theorem

Availability is often measured in nines (99.9 percent allows about 8.8 hours of downtime per
year). Remove single points of failure with redundancy across instances and availability zones,
use health checks and automatic failover, and degrade gracefully when a dependency fails.
Resilience patterns: timeouts on every network call, retries with exponential backoff and
jitter (only for idempotent operations), circuit breakers that stop calling a failing service,
bulkheads that isolate resources, and rate limiting to protect against overload.

The CAP theorem says that during a network partition a distributed system must choose between
consistency (every read sees the latest write) and availability (every request gets a
response). Strong consistency suits payments and inventory; eventual consistency suits social
feeds and like counts. Idempotency (the same request applied twice has the same effect)
makes retries safe.

## Observability and operations

Logs record discrete events (use structured JSON logs with a request id to trace one request
across services). Metrics are numeric time series such as request rate, error rate and latency
percentiles (p50, p95, p99); averages hide slow outliers. Traces follow a request through every
service and show where time is spent. Alerts should fire on symptoms users feel (high error
rate, slow responses) rather than on every internal blip. Liveness checks tell the orchestrator
to restart a stuck process; readiness checks tell the load balancer whether to send traffic.
Deploy safely with CI pipelines, database migrations that are backward compatible, and blue-green
or canary releases with fast rollback.

## Example: designing a URL shortener

Requirements: create short links, redirect quickly, high read-to-write ratio (perhaps 100:1),
links never collide. API: POST /links returns a short code; GET /{code} redirects with 301 or
302. Generate codes by base62-encoding a unique id from a counter or ID generator (no
collisions, predictable) or by hashing the URL and handling collisions. Store code to URL
mappings in a key-value store or a relational table with an index on code. Cache hot codes in
Redis and serve redirects from the edge; reads scale with replicas and caching. Add rate
limiting to prevent abuse, analytics through an async event queue so redirects stay fast, and
expiry for links with a TTL. Discuss custom aliases, malicious URL scanning and how to shard
by code when storage grows.
