# JavaScript and Web Development

## JavaScript fundamentals: types, scope and hoisting

JavaScript has primitive types (string, number, bigint, boolean, undefined, null, symbol) and
objects (including arrays and functions). Primitives are copied by value; objects are shared by
reference. `==` performs type coercion ("0" == 0 is true) while `===` compares without
coercion, so prefer `===`. typeof null is "object", a historical quirk.

`var` is function-scoped and hoisted with the value undefined. `let` and `const` are
block-scoped and are hoisted into a "temporal dead zone", so using them before declaration
throws. `const` prevents rebinding, not mutation of the object it points to. Function
declarations are hoisted completely, function expressions are not.

## Closures, this and prototypes

A closure is a function that remembers the variables of the scope where it was created. Closures
enable private state (counters, module patterns), callbacks that remember context, and are
behind the classic loop bug where `var` in a loop shares one variable across all callbacks.

The value of `this` depends on how a function is called: as a method (the object), as a plain
function (undefined in strict mode), with `new` (the new object), or explicitly via call,
apply and bind. Arrow functions do not have their own `this`; they capture it from the
enclosing scope, which makes them convenient for callbacks. Objects inherit through the
prototype chain: property lookups walk up `__proto__` links until found. ES6 classes are syntax
over prototypes.

## Event loop and asynchronous JavaScript

JavaScript runs on a single thread with an event loop. Synchronous code runs on the call stack;
asynchronous work (timers, network, I/O) is handed to the browser or Node.js runtime, and its
callbacks are queued. After the stack empties, the loop runs all microtasks (promise callbacks,
queueMicrotask) before the next macrotask (setTimeout, I/O, UI events). That is why a resolved
promise's then runs before a setTimeout of 0 ms.

Callbacks led to deeply nested "callback hell". Promises represent a future value with
pending, fulfilled and rejected states and can be chained. async/await is syntax over promises
that reads like synchronous code; errors are caught with try/catch. Promise.all runs tasks in
parallel and fails fast, Promise.allSettled waits for all, and Promise.race resolves with the
first. Long CPU work blocks the loop and freezes the UI; move it to a Web Worker.

## The browser: DOM, rendering and storage

The browser parses HTML into the DOM tree and CSS into the CSSOM, combines them into a render
tree, computes layout (reflow) and paints pixels. Changing geometry triggers reflow, which is
expensive; batching DOM updates and animating transform and opacity keeps pages smooth. Events
propagate in a capture phase and then bubble up, which enables event delegation: one listener
on a parent handles events for many children.

Client-side storage: cookies (sent with every request, can be HttpOnly and Secure), localStorage
(persistent, about 5 MB, readable by any script on the page, so exposed to XSS), sessionStorage
(per tab) and IndexedDB (larger structured data). Debouncing delays a function until input stops
(search boxes); throttling limits how often it can run (scroll handlers).

## React fundamentals

React builds UIs from components: functions that take props and return JSX describing the UI.
State is data that changes over time; updating state re-renders the component. React compares
the new virtual DOM with the previous one (reconciliation) and applies the minimal DOM changes.
Keys on list items let React match elements between renders; using array indexes as keys
breaks when items are reordered.

Hooks: useState for local state, useEffect for side effects after render (subscriptions,
fetching) with a dependency array and cleanup function, useMemo and useCallback to memoise
expensive values and stable function references, useRef for mutable values that do not trigger
renders and for DOM access, and useContext to read shared values without prop drilling. Server
state (data from an API) is usually managed by a library such as TanStack Query, which caches,
deduplicates, retries and refetches requests, instead of being copied into global state.

## Web security: XSS, CSRF, CORS and authentication

Cross-site scripting (XSS) injects scripts into a page that then run with the user's
privileges. Prevent it by escaping output (React escapes by default), avoiding raw HTML
injection, sanitising rich content and setting a strict Content-Security-Policy. Cross-site
request forgery (CSRF) tricks a logged-in browser into sending a request with its cookies;
SameSite cookies and CSRF tokens prevent it, and bearer tokens in headers are not sent
automatically. CORS lets a server tell browsers which other origins may read its responses;
it protects users, not servers, and is not authentication.

Token-based auth commonly uses a short-lived access token (often a JWT) plus a refresh token.
Storing tokens in localStorage is simple but readable by XSS; HttpOnly cookies hide them from
scripts but require CSRF protection. A JWT is signed, not encrypted, so it must never contain
secrets.

## Performance and the network

Measure with Core Web Vitals: Largest Contentful Paint (loading), Interaction to Next Paint
(responsiveness) and Cumulative Layout Shift (visual stability). Improve them with code
splitting and lazy loading, compressing and resizing images, caching with Cache-Control and
content-hashed file names, serving static assets from a CDN, and avoiding layout shifts by
reserving space for images. Single-page apps load once and render on the client, which makes
navigation fast but the first load slower and SEO harder; server-side rendering and static
generation send ready HTML for faster first paint.
