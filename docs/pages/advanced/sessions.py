"""Sessions — /docs/advanced/sessions."""

from refast.components import Alert, Container, Heading, Markdown, Separator

PAGE_TITLE = "Sessions"
PAGE_ROUTE = "/docs/advanced/sessions"


def warning_comp(message: str):
    return Alert(
        title="Careful",
        message=message,
        variant="warning",
    )


def render(ctx):
    """Render the sessions guide page."""
    from docs.app import docs_layout

    content = Container(
        class_name="max-w-4xl mx-auto p-6",
        children=[
            Heading(PAGE_TITLE, level=1),
            Separator(class_name="my-4"),
            Markdown(content=CONTENT, custom_tags={"Warning": warning_comp}),
        ],
    )
    return docs_layout(ctx, content, PAGE_ROUTE)


CONTENT = r"""
## Overview

A session is the server-side record of who is making a request, carried between requests and WebSocket connections by an HMAC-SHA256 signed cookie. Refast ships a complete server-side session layer — a Session object, pluggable in-memory and Redis stores, and a pure-ASGI middleware that works across both HTTP and WebSocket scopes.

<Warning>
Three unrelated things in Refast carry the word "session": `ctx.session` (the
server-side object on this page), `ctx.store.session` (the browser's
`sessionStorage`, see [State Management](/docs/concepts/state)), and the signed
session id in the `refast_session` cookie. Only the first is server-side state.
</Warning>

## `ctx.session`

`ctx.session` is a `refast.session.Session`: a dict-like mapping backed by a server-side `SessionStore` whenever `SessionMiddleware` is active.

```python
from refast import Context

async def login_handler(ctx: Context, user_id: str):
    # Rotate the session ID on privilege elevation to prevent session fixation
    await ctx.session.regenerate()
    ctx.session.set("user_id", user_id)
    ctx.session.set("roles", ["member"])
    await ctx.session.save()

async def logout_handler(ctx: Context):
    # Delete from store and expire the browser cookie (Max-Age=0)
    await ctx.session.destroy()
```

| Method / Property | Signature | Notes |
|---|---|---|
| `get` | `get(key, default=None)` | Read a value. |
| `set` | `set(key, value)` | Write a value and mark the session modified. |
| `delete` | `delete(key)` | Remove one key. |
| `clear` | `clear()` | Empty every key, keeping the session ID. |
| `regenerate` | `await regenerate()` | Rotate to a fresh 256-bit `secrets.token_urlsafe(32)` ID and delete the old store entry (anti-fixation). |
| `destroy` | `await destroy()` | Delete from the store, mark `is_destroyed`, and prevent resurrection; HTTP responses emit a `Max-Age=0` deletion cookie. |
| `save` | `await save(ttl=None)` | Persist to the store if modified or rotated (with automatic CAS merge-retry on Redis). |
| `set_expiry` | `set_expiry(seconds)` | Set an absolute expiration time from now. |
| `keys` / `values` / `items` | — | Iteration over the stored mapping. |
| `to_dict` | `to_dict()` | Deep-copied dict including timestamps and `_version`. |
| `is_modified` | `bool` | Tracks both direct writes and nested mutations (e.g., `session["items"].append("x")`) via initial-data snapshot comparison. |
| `is_destroyed` / `is_new` / `is_expired` | `bool` | Lifecycle flags inspected by `SessionMiddleware`. |
| `id` / `session_id` | `str` | Cryptographically random 256-bit session identifier. |

Bracket access works alongside the methods: `ctx.session["role"] = "admin"` is equivalent to `ctx.session.set("role", "admin")`, `del ctx.session["role"]` deletes a key, and `"role" in ctx.session` tests membership.

## Recommended Setup (`RefastApp.create_fastapi_app`)

The simplest and safest way to wire sessions (and security middleware) is `RefastApp.create_fastapi_app()` or `RefastApp.mount_to()`. Both helpers mount `SessionMiddleware` as the **outer** middleware and `SecurityMiddleware` as the **inner** middleware (accounting for Starlette's LIFO middleware order) so `scope["state"]["session"]` is populated before CSRF checks and route handlers run:

```python
import os
from refast import RefastApp, Context
from refast.session import RedisSessionStore

ui = RefastApp(
    title="My App",
    secret_key=os.environ["REFAST_SECRET_KEY"],
)

app = ui.create_fastapi_app(
    session_store=RedisSessionStore(redis_url=os.environ["REDIS_URL"]),
    session_kwargs={"cookie_max_age": 3600},
)
```

If `WEB_CONCURRENCY > 1` is detected while `MemorySessionStore` is configured, `mount_to()` / `create_fastapi_app()` emits a `UserWarning` reminding you to switch to a shared store such as `RedisSessionStore`.

## Pure-ASGI `SessionMiddleware` (HTTP + WebSocket)

`refast.session.SessionMiddleware` is a **pure-ASGI middleware** that processes both `http` and `websocket` scopes:

- **Cookie Signing**: Session cookies are HMAC-SHA256 signed as `<session_id>.<signature>` using `secret_key` and verified with constant-time comparison (`hmac.compare_digest`). If `secret_key` is omitted, an ephemeral per-process secret is generated and a warning is logged — always pass an explicit `secret_key` in production so sessions survive restarts and work across workers.
- **Works on HTTP and WebSockets**: The middleware attaches the loaded `Session` to `scope["state"]["session"]`, which Refast wires directly into `ctx.session` for both HTTP page renders and live WebSocket callbacks.
- **Auto-Persisted on WebSockets**: Changes made to `ctx.session` inside WebSocket callbacks are saved back to the store when you call `await ctx.session.save()` and automatically on WebSocket disconnect (or read-only sessions refresh their sliding TTL via `store.touch()`).
- **No Phantom Cookies**: Unmodified anonymous requests do not emit a `Set-Cookie` header. Read-only requests for an existing session refresh the store TTL via `store.touch()` without re-emitting cookies.
- **Clean Destruction**: Calling `await ctx.session.destroy()` deletes the store entry, prevents the middleware from re-saving the session, and sends a `Max-Age=0` / epoch `Expires` cookie deletion header on HTTP responses.

```python
from fastapi import FastAPI
from refast import RefastApp
from refast.session import MemorySessionStore, SessionMiddleware

app = FastAPI()
app.add_middleware(
    SessionMiddleware,
    store=MemorySessionStore(default_ttl=3600, max_entries=10_000),
    secret_key="your-strong-random-secret-key",
    cookie_name="refast_session",
    cookie_max_age=3600,
    cookie_httponly=True,
    cookie_samesite="lax",
)

ui = RefastApp(title="My App")
app.include_router(ui.router)
```

| Parameter | Type | Default | Purpose |
|---|---|---|---|
| `store` | `SessionStore \| None` | `MemorySessionStore()` | Backing session store (`MemorySessionStore` or `RedisSessionStore`). |
| `secret_key` | `str \| None` | `None` | Key for HMAC-SHA256 cookie signing. Generates an ephemeral secret with a warning if omitted. |
| `cookie_name` | `str` | `"refast_session"` | Cookie key holding the signed `<id>.<sig>` value. |
| `cookie_max_age` | `int` | `3600` | Cookie and sliding store TTL in seconds. |
| `cookie_path` | `str` | `"/"` | Cookie path attribute. |
| `cookie_domain` | `str \| None` | `None` | Cookie domain attribute. |
| `cookie_secure` | `bool \| None` | `None` | `None` auto-detects `https` / `wss` from the ASGI scope; pass `True` or `False` to override. |
| `cookie_httponly` | `bool` | `True` | Prevent JavaScript access to the session cookie. |
| `cookie_samesite` | `str` | `"lax"` | SameSite cookie policy (`"lax"`, `"strict"`, or `"none"`). |

### Reading `ctx.session` in Pages, Callbacks, and FastAPI Routes

Inside Refast pages and WebSocket callbacks, access `ctx.session` directly:

```python
@ui.page("/dashboard")
def dashboard(ctx: Context):
    user_id = ctx.session.get("user_id")
    ...

async def update_preferences(ctx: Context, theme: str):
    ctx.session["theme"] = theme
    await ctx.session.save()  # Persist immediately across tabs and reloads
```

In plain FastAPI HTTP or WebSocket routes, use the `get_session` dependency (accepts any `HTTPConnection`):

```python
from fastapi import Depends
from refast.session import Session, get_session

@app.get("/api/whoami")
async def whoami(session: Session = Depends(get_session)):
    return {"user_id": session.get("user_id"), "session_id": session.id}
```

## Stores

Both built-in stores implement the `SessionStore` interface (`get`, `set`, `delete`, `exists`, `touch`, `clear_expired`), so switching between development and production requires changing only the store instance.

### `MemorySessionStore`

```python
from refast.session import MemorySessionStore

store = MemorySessionStore(
    default_ttl=3600,
    cleanup_interval=300,
    max_entries=10_000,
)
```

- **Bounded LRU Capacity**: Holds at most `max_entries` (default `10_000`) sessions in an `OrderedDict`. When capacity is reached, expired entries are purged first and least-recently-used sessions are evicted.
- **Lazy Auto-Cleanup**: Automatically starts its periodic expiration task when first accessed inside a running event loop (call `await store.stop_cleanup()` on shutdown if desired).
- **Deep-Copy Isolation**: Both `get()` and `set()` deep-copy session payloads so concurrent in-process mutations cannot corrupt stored entries.
- **Single-Worker Only**: Data lives in process memory and is lost on restart or unshared across workers.

### `RedisSessionStore`

Requires `pip install refast[redis]`. Recommended for all multi-worker and production deployments:

```python
from refast.session import RedisSessionStore

store = RedisSessionStore(
    redis_url="redis://localhost:6379/0",
    prefix="refast:session:",
    default_ttl=3600,
    socket_connect_timeout=5.0,
    socket_timeout=5.0,
    health_check_interval=30,
    max_connections=50,
)
```

- **Production Timeouts & Pooling**: Configures `socket_connect_timeout`, `socket_timeout`, `health_check_interval`, and `max_connections` by default (or pass your own pre-configured async `client=`).
- **Atomic Lua CAS (`_version`)**: `RedisSessionStore` tracks a monotonic `_version` field using an atomic Redis Lua compare-and-swap script. When concurrent requests modify different keys in the same session, `session.save()` automatically reloads, merges non-conflicting key changes, and retries up to 5 times before raising `SessionConflictError`.
- **Safe Expiry & Shutdown**: Passing `ttl <= 0` deletes the key immediately rather than issuing an invalid `SETEX 0`. Call `await store.aclose()` during FastAPI lifespan shutdown to cleanly close owned Redis connections.

## Choosing Somewhere to Put a Value

| | `ctx.state` | `ctx.session` | `ctx.store.local` | `ctx.store.session` | Cookie |
|---|---|---|---|---|---|
| Lives in | Server, on `Context` | Server store, keyed by signed ID | Browser `localStorage` | Browser `sessionStorage` | Browser, sent on every request |
| Survives reload | No | Yes | Yes | Yes | Yes |
| Survives closing the tab | No | Yes (until TTL) | Yes | No | Per `max_age` |
| Visible to other tabs | No | Yes (same signed cookie & store) | Yes | No | Yes |
| Works in pages & WS callbacks | Yes | Yes (with `SessionMiddleware`) | Synced via WS | Synced via WS | `ctx.request.cookies` |
| Needs setup | No | `SessionMiddleware` + store | No | No | No |

The standard authentication pattern stores only an identifier (such as `user_id`) in `ctx.session`, rotates the ID with `await ctx.session.regenerate()` upon login, and loads profile/permissions from your database on demand.

## Next Steps

- [Security](/docs/advanced/security) — `create_fastapi_app()`, CSRF, CSP nonces, and WebSocket origin checks
- [State Management](/docs/concepts/state) — `ctx.state` locking and encrypted browser stores
- [File Transfers](/docs/concepts/file-transfers) — `ui.file_store`, the other server-side store
"""
