# Computer Networks

## OSI and TCP/IP models

The OSI model has seven layers: physical (bits on a medium), data link (frames, MAC
addresses, switches), network (packets, IP addresses, routing), transport (end-to-end delivery,
ports, TCP/UDP), session, presentation (encoding, encryption) and application (HTTP, DNS,
SMTP). The practical TCP/IP model merges these into four layers: link, internet (IP), transport
(TCP, UDP) and application. Each layer adds its own header as data travels down the stack
(encapsulation) and strips it on the way up. Devices map to layers: hubs (physical), switches
(data link), routers (network), and load balancers can work at layer 4 (TCP) or layer 7 (HTTP).

## TCP vs UDP

TCP is connection-oriented and reliable: it delivers a byte stream in order, without loss or
duplication. A connection starts with a three-way handshake (SYN, SYN-ACK, ACK) and ends with
FIN/ACK exchanges. Reliability comes from sequence numbers, acknowledgements and
retransmission after timeouts. Flow control uses the receiver's advertised window so a fast
sender does not overwhelm a slow receiver. Congestion control (slow start, congestion
avoidance, fast retransmit and recovery) adapts the sending rate to network capacity.

UDP is connectionless: it sends independent datagrams with no handshake, ordering or
retransmission, so it has lower latency and overhead. It suits DNS lookups, live video, voice
and games, where a late packet is useless anyway. QUIC, used by HTTP/3, runs over UDP and
implements reliability, encryption and multiplexed streams in user space, avoiding TCP's
head-of-line blocking across streams.

## IP addressing, subnets and NAT

An IPv4 address is 32 bits, written as four octets (192.168.1.10). CIDR notation such as /24
says how many leading bits are the network part; a /24 has 256 addresses (254 usable hosts).
Private ranges (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16) are not routed on the internet.
NAT lets many devices share one public IP by rewriting addresses and ports at the router.
IPv6 uses 128-bit addresses to solve address exhaustion. ARP maps an IP address to a MAC
address on a local network, and DHCP automatically assigns IP addresses, gateways and DNS
servers to hosts. Routers forward packets using routing tables built by protocols such as OSPF
inside an organisation and BGP between networks on the internet.

## DNS

DNS translates domain names into IP addresses. A browser checks its cache, then the operating
system, then a recursive resolver (often the ISP's or a public resolver). The resolver asks a
root server, which points to the top-level-domain server (.com), which points to the domain's
authoritative name server, which returns the record. Results are cached for their TTL. Record
types: A (IPv4), AAAA (IPv6), CNAME (alias to another name), MX (mail server), TXT
(verification, SPF) and NS (name servers). DNS mostly uses UDP port 53 and falls back to TCP
for large responses. Low TTLs allow faster failover; high TTLs reduce lookups.

## HTTP and HTTPS

HTTP is a stateless request/response protocol. Methods: GET (read, safe and idempotent), POST
(create or act, not idempotent), PUT (replace, idempotent), PATCH (partial update) and DELETE
(idempotent). Status codes: 2xx success (200 OK, 201 Created, 204 No Content), 3xx redirects
(301, 302, 304 Not Modified), 4xx client errors (400, 401 Unauthorized meaning not
authenticated, 403 Forbidden meaning authenticated but not allowed, 404, 409 Conflict, 422,
429 Too Many Requests) and 5xx server errors (500, 502 Bad Gateway, 503 Service Unavailable,
504 Gateway Timeout). Headers carry metadata such as Content-Type, Authorization,
Cache-Control and cookies, which add state on top of the stateless protocol.

HTTP/1.1 reuses connections with keep-alive but suffers head-of-line blocking. HTTP/2
multiplexes many streams over one TCP connection with header compression. HTTP/3 runs over
QUIC. HTTPS is HTTP over TLS: the TLS handshake authenticates the server with a certificate
signed by a trusted certificate authority and agrees on session keys using asymmetric
cryptography (ECDHE), then encrypts traffic with fast symmetric encryption (AES-GCM).

## What happens when you type a URL

The browser parses the URL, checks its caches and HSTS list, and resolves the domain through
DNS. It opens a TCP connection (three-way handshake) or QUIC connection, performs the TLS
handshake and sends an HTTP request. The request may pass through a CDN, load balancer and
reverse proxy before reaching an application server, which may query caches and databases and
returns a response. The browser parses HTML into the DOM and CSS into the CSSOM, fetches
scripts, images and styles (often in parallel), runs JavaScript, builds the render tree, lays
out the page and paints it. Mentioning caching at each step, connection reuse and the
difference between DNS, TCP, TLS and HTTP is what makes this answer strong.

## Sockets, WebSockets and real-time communication

A socket is an endpoint identified by IP address and port; a TCP connection is identified by
the 4-tuple of source and destination IP and port. Servers bind, listen and accept
connections. Polling repeatedly asks the server for updates and wastes requests; long polling
holds a request open until data is available. Server-Sent Events (SSE) keep one HTTP response
open and stream text events from server to client, with automatic reconnection, which fits
streaming notifications or LLM tokens. WebSockets upgrade an HTTP connection into a full-duplex
channel for chat and multiplayer games. Proxies and load balancers need idle timeouts and
keep-alive pings configured for long-lived connections.

## Network security basics

Firewalls filter traffic by address, port and protocol. TLS protects data in transit from
eavesdropping and tampering; certificates prevent man-in-the-middle attacks. Common web
threats: cross-site scripting (injecting scripts into pages; prevented by output encoding and
Content-Security-Policy), cross-site request forgery (tricking a logged-in browser into
sending requests; prevented by SameSite cookies and CSRF tokens), SQL injection (prevented by
parameterised queries), and denial-of-service attacks (mitigated by rate limiting, CDNs and
autoscaling). CORS is a browser mechanism that controls which other origins may read responses
from an API; it is not an authentication mechanism.
