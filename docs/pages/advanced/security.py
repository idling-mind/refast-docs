"""Security — /docs/advanced/security."""

from refast.components import Container, Heading, Markdown, Separator, Alert

PAGE_TITLE = "Security"
PAGE_ROUTE = "/docs/advanced/security"

def warning_comp(message: str):
    return Alert(
        title="Warning",
        message=message,
        variant="warning",
    )


def render(ctx):
    """Render the security guide page."""
    from docs.app import docs_layout

    content = Container(
        class_name="max-w-4xl mx-auto p-6",
        children=[
            Heading(PAGE_TITLE, level=1),
            Separator(class_name="my-4"),
            Markdown(content=CONTENT, custom_tags={"Warning": warning_comp}),
            # Markdown(content=CONTENT),
        ],
    )
    return docs_layout(ctx, content, PAGE_ROUTE)


CONTENT = r"""
## Overview

Security is a core design principle of Refast. The framework provides built-in mechanisms to safeguard your applications against common web vulnerabilities, including Cross-Site Request Forgery (CSRF), Cross-Site WebSocket Hijacking (CSWSH), rate-limiting abuse, Cross-Site Scripting (XSS), and clickjacking or MIME-sniffing exploits.

You can wire session and security middleware together in a single call with `RefastApp.create_fastapi_app()` or `RefastApp.mount_to()`, or attach `SecurityMiddleware` and individual security primitives directly to your FastAPI application.

---

## Quick Production Setup (`create_fastapi_app` / `mount_to`)

Starlette executes middleware in LIFO order (the last middleware added runs outermost). Refast provides two helpers on `RefastApp` that mount your router and wire `SessionMiddleware` (outer) and `SecurityMiddleware` (inner) in the exact order required so `scope["state"]["session"]` is populated before CSRF and security checks run:

```python
import os
from refast import RefastApp, Context
from refast.components import Column, Heading, Text
from refast.session import RedisSessionStore

ui = RefastApp(
    title="Secured App",
    secret_key=os.environ["REFAST_SECRET_KEY"],
    allowed_origins=["https://app.example.com"],
)

@ui.page("/")
def home(ctx: Context):
    return Column(
        class_name="p-8",
        children=[
            Heading("Secured App"),
            Text("Protected by SessionMiddleware and SecurityMiddleware."),
        ],
    )

# Single-call FastAPI creation with sessions + security wired in LIFO order
app = ui.create_fastapi_app(
    session_store=RedisSessionStore(redis_url=os.environ["REDIS_URL"]),
    security_kwargs={"trusted_proxies": ["10.0.0.0/8"]},
)
```

If you already own a `FastAPI` instance (for example with custom lifespan hooks or REST routes), call `ui.mount_to(app, ...)` instead:

```python
from fastapi import FastAPI

app = FastAPI()
ui.mount_to(
    app,
    prefix="",
    enable_security=True,
    enable_sessions=True,
    session_store=RedisSessionStore(redis_url=os.environ["REDIS_URL"]),
    security_kwargs={"trusted_proxies": ["10.0.0.0/8"]},
    session_kwargs={"cookie_max_age": 7200},
)
```

Both helpers propagate `ui.secret_key` and `ui.allowed_origins` to the middlewares, warn if an ephemeral per-process secret had to be generated, and warn if `MemorySessionStore` or `MemoryFileStore` is active while `WEB_CONCURRENCY > 1`.

---

## SecurityMiddleware

`SecurityMiddleware` is a pure-ASGI middleware that protects both `http` and `websocket` scopes without buffering streaming HTTP responses or bypassing WebSocket handshakes.

### Order of Operations

**On HTTP requests:**
1. **Per-Request CSP Nonce**: Generates a cryptographic nonce (`secrets.token_urlsafe(16)`) and stores it in `scope["state"]["csp_nonce"]` so Refast's HTML shell attaches `nonce="..."` to bootstrap scripts.
2. **Rate Limit Check**: Evaluates the client's sliding-window quota (unless the path matches `rate_limit_exempt_paths`). Exceeded requests return HTTP `429` with `Retry-After` and `X-RateLimit-*` headers.
3. **CSRF Validation**: On non-safe methods (`POST`, `PUT`, `DELETE`, `PATCH`, unless matching `csrf_exempt_paths`), validates the double-submit cookie and `X-CSRF-Token` header (or form field for small `application/x-www-form-urlencoded` bodies). Failures return HTTP `403`.
4. **Response Headers**: Adds `Content-Security-Policy` (with the per-request nonce, while preserving any explicit route-level CSP header such as `Content-Security-Policy: sandbox` on inline `/api/file/{id}` responses), HTTPS-only `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `X-Frame-Options` (aligned with default CSP `frame-ancestors`), `X-XSS-Protection: 0`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`.
5. **CSRF Cookie Issuance (Non-Rotating)**: On `GET` requests, issues a signed `csrf_token` cookie only if the client does not already carry a valid, unexpired token (or if the session ID changed). Valid tokens are not rotated on `GET`, preventing concurrent-tab `403` races.

**On WebSocket handshakes:**
1. **Origin Validation**: Verifies the `Origin` header via `validate_websocket_origin()` (same-origin by default, or against `allowed_origins`). Rejected upgrades close with code `1008`.
2. **Handshake Rate Limiting**: Enforces the same sliding-window rate limiter on upgrade requests (unless exempt). Exceeded upgrades close with code `4429`.

### Configuration Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `secret_key` | `str` | *(required)* | Key used to HMAC-sign CSRF tokens. |
| `csrf_enabled` | `bool` | `True` | Toggle CSRF protection on non-safe HTTP methods. |
| `csrf_config` | `CSRFConfig \| None` | `None` | Detailed CSRF cookie, header, and expiry settings. |
| `csrf_exempt_paths` | `Iterable[str] \| None` | `None` | Exact paths or `prefix*` patterns exempt from CSRF checks. |
| `rate_limit_enabled` | `bool` | `True` | Toggle sliding-window rate limiting for HTTP and WebSocket upgrades. |
| `rate_limit` | `int` | `100` | Maximum requests allowed per window. |
| `rate_limit_window` | `int` | `60` | Sliding window duration in seconds. |
| `rate_limit_max_entries` | `int` | `10_000` | Maximum distinct keys tracked in memory (LRU eviction). |
| `rate_limit_exempt_paths` | `Iterable[str] \| None` | `None` | Exact paths or `prefix*` patterns exempt from rate limiting. |
| `csp` | `ContentSecurityPolicy \| None` | `None` | Custom CSP policy; defaults to `ContentSecurityPolicy.for_refast(nonce=...)` aligned with `x_frame_options`. |
| `hsts_enabled` | `bool` | `True` | Emit `Strict-Transport-Security` on HTTPS requests only (direct `https`/`wss` or verified `X-Forwarded-Proto` via `trusted_proxies`). |
| `hsts_max_age` | `int` | `31536000` | HSTS max-age in seconds (1 year). |
| `hsts_include_subdomains` | `bool` | `True` | Append `includeSubDomains` to the HSTS header. |
| `hsts_preload` | `bool` | `False` | Append `preload` to the HSTS header. |
| `x_content_type_options` | `bool` | `True` | Emit `X-Content-Type-Options: nosniff`. |
| `x_frame_options` | `str` | `"DENY"` | Framing policy (`"DENY"` aligns default CSP `frame-ancestors` to `'none'`; `"SAMEORIGIN"` aligns to `'self'`; `""` disables). |
| `x_xss_protection` | `bool` | `True` | Emit `X-XSS-Protection: 0` (disables buggy legacy browser XSS auditors); omit when `False`. |
| `trusted_proxies` | `list[str] \| None` | `None` | Trusted reverse-proxy IPs or CIDRs for `X-Forwarded-For` and `X-Forwarded-Proto`. |
| `allowed_origins` | `list[str] \| None` | `None` | Allowed WebSocket origins (`None` = same-origin, `["*"]` = allow all, list = exact match). |
| `require_ws_origin` | `bool` | `False` | Reject WebSocket handshakes that omit the `Origin` header. |

### Complete Manual Middleware Example

```python
import os
from fastapi import FastAPI
import uvicorn
from refast import RefastApp, Context
from refast.components import Column, Heading, Text
from refast.security import SecurityMiddleware, ContentSecurityPolicy, CSRFConfig

app = FastAPI()
IS_PRODUCTION = os.getenv("ENV") == "production"

csp = ContentSecurityPolicy.for_refast()
if IS_PRODUCTION:
    csp.img_src = ["'self'", "data:", "https://trusted-assets.com"]
    csp.connect_src = ["'self'", "wss:"]
    csp.frame_ancestors = ["'none'"]
    csp.upgrade_insecure_requests = True

app.add_middleware(
    SecurityMiddleware,
    secret_key=os.getenv("SECRET_KEY", "dev-secure-key-32-chars-at-least"),
    csrf_enabled=True,
    csrf_config=CSRFConfig(
        cookie_name="csrf_token",
        cookie_secure=IS_PRODUCTION,
        cookie_httponly=False,         # Must be False so FileUploader JS can read the cookie
        token_expiry=3600,
    ),
    csrf_exempt_paths=["/webhooks/*"],
    rate_limit_enabled=True,
    rate_limit=100,
    rate_limit_window=60,
    rate_limit_max_entries=10_000,
    rate_limit_exempt_paths=["/healthz"],
    trusted_proxies=["10.0.0.0/8"] if IS_PRODUCTION else None,
    allowed_origins=["https://app.example.com"] if IS_PRODUCTION else None,
    require_ws_origin=IS_PRODUCTION,
    csp=csp,
    hsts_enabled=IS_PRODUCTION,
    hsts_include_subdomains=True,
    hsts_preload=False,
)

ui = RefastApp(title="Secured App")

@ui.page("/")
def home(ctx: Context):
    return Column(
        class_name="p-8 h-screen",
        align="center",
        justify="center",
        children=[
            Heading("Secured App"),
            Text("This app is protected by Refast's pure-ASGI SecurityMiddleware."),
        ],
    )

app.include_router(ui.router)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
```

---

## WebSocket Security (CSWSH & DoS Protection)

Because Refast drives UI interactions over a persistent `/ws` connection, `RefastApp` enforces WebSocket origin, authentication, frame size, concurrency, and client event restrictions directly on the router — even if `SecurityMiddleware` is not mounted.

| `RefastApp` Parameter | Type | Default | Description |
|---|---|---|---|
| `allowed_origins` | `list[str] \| None` | `None` | Allowed `Origin` values for `/ws` and `EventStream`. `None` enforces strict same-origin matching against the `Host` header and scheme; `["*"]` opts out; a list requires an exact normalized match. |
| `ws_auth_hook` | `Callable[[WebSocket], Awaitable[bool] \| bool] \| None` | `None` | Optional sync or async hook run before accepting the WebSocket handshake. Returning `False` rejects the connection with close code `1008`. |
| `max_ws_message_bytes` | `int` | `1_048_576` | Maximum inbound WebSocket frame size (1 MiB default). Oversized frames close the connection with code `1009`. |
| `max_concurrent_callbacks` | `int` | `32` | Per-connection concurrency cap for in-flight callbacks, preventing task-flooding DoS. |

### Shared Origin Validation (`validate_websocket_origin`)

`SecurityMiddleware`, `RefastRouter`, and `EventStream` all share the canonical `validate_websocket_origin` helper from `refast.security.origin`. It normalizes scheme, IPv6 brackets, and default ports (`:80` / `:443`), rejects `"null"` or malformed origins with paths/userinfo, and verifies scheme alignment (`https` ↔ `wss`, `http` ↔ `ws`) in same-origin mode.

```python
from fastapi import WebSocket
from refast import RefastApp

async def authenticate_ws(ws: WebSocket) -> bool:
    session = getattr(ws.state, "session", None)
    return bool(session and session.get("user_id"))

ui = RefastApp(
    title="Authenticated Workspace",
    secret_key="your-strong-secret-key",
    allowed_origins=["https://app.example.com"],
    ws_auth_hook=authenticate_ws,
    max_ws_message_bytes=512 * 1024,   # 512 KiB max message
    max_concurrent_callbacks=16,
)
```

### Restricting Client-Emitted Events (`allow_client=True`)

By default, event handlers registered with `@ui.on("event:name")` are **server-internal only** — untrusted WebSocket clients cannot trigger them by sending a raw `{"type": "event", ...}` frame. To intentionally expose a custom event to browser clients, opt in explicitly with `allow_client=True`:

```python
@ui.on("chat:typing", allow_client=True)
async def handle_typing(ctx: Context, event):
    # Explicitly opted in for client-emitted WebSocket events
    ...

@ui.on("billing:invoice_paid")
async def handle_invoice_paid(ctx: Context, event):
    # Default allow_client=False — rejected if sent by a browser client
    ...
```

---

## CSRF Protection

Refast protects state-changing HTTP endpoints (`POST`, `PUT`, `DELETE`, `PATCH`) from Cross-Site Request Forgery via the **Double-Submit Cookie Pattern** with HMAC-SHA256 signature verification. When a session is active, CSRF tokens are bound to the session ID.

- File uploads via `FileUploader` send multipart HTTP `POST` requests to `/api/upload`. The frontend client reads the `csrf_token` cookie and automatically attaches it as the `X-CSRF-Token` header.
- Valid, non-expired CSRF cookies are **not rotated on `GET` requests**, so parallel tab loads or asset fetches never invalidate an in-flight upload token.
- Use `csrf_exempt_paths` (supporting exact paths or `prefix*` wildcards) for signed external webhooks that use their own HMAC verification.

### Complete Example Application

```python
from fastapi import FastAPI
import uvicorn
from refast import RefastApp, Context
from refast.components import Column, Heading, FileUploader
from refast.security import SecurityMiddleware, CSRFConfig

app = FastAPI()

app.add_middleware(
    SecurityMiddleware,
    secret_key="my-secret-key-change-in-production",
    csrf_enabled=True,
    csrf_config=CSRFConfig(
        cookie_name="csrf_token",
        cookie_secure=False,  # Set True in production over HTTPS
        token_expiry=3600,
    ),
    rate_limit_enabled=False,
)

ui = RefastApp(title="Secure Upload App")

async def handle_upload_complete(ctx: Context, files: list[dict]):
    for f in files:
        content = await ctx.app.file_store.get_file(f["id"])
        # Process uploaded bytes safely...
    await ctx.show_toast(f"Uploaded {len(files)} files securely!", variant="success")

@ui.page("/")
def upload_page(ctx: Context):
    return Column(
        class_name="p-8 max-w-md mx-auto",
        children=[
            Heading("Secure File Upload", level=2),
            FileUploader(
                label="Select or drag files here",
                multiple=True,
                on_upload_complete=ctx.callback(handle_upload_complete),
            ),
        ],
    )

app.include_router(ui.router)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
```

---

## Rate Limiting

Abuse and denial-of-service attempts are mitigated by a concurrency-safe, bounded **Sliding Window** `RateLimiter`:

- **Trusted Proxy IP Extraction**: By default, `RateLimiter` keys off the direct peer IP (`request.client.host`) and ignores spoofable `X-Forwarded-For` headers. When `trusted_proxies` (IPs or CIDR blocks) is configured, it verifies the peer IP is trusted and parses `X-Forwarded-For` **right-to-left**, stopping at the first untrusted hop.
- **Bounded Memory (`max_entries`)**: Tracks at most `max_entries` (default `10_000`) distinct keys in an `OrderedDict`, purging expired entries first and evicting least-recently-used keys to prevent unbounded memory growth under IP-spray attacks.
- **Race-Free Custom Keys**: `@limiter.limit(key=...)` passes the key function per call rather than mutating shared limiter state, making it safe across concurrent requests and multiple decorated routes.

### Standalone & Decorator Usage

```python
from fastapi import FastAPI, HTTPException, Request
from refast import RefastApp, Context
from refast.components import Column, Heading, Text
from refast.security import RateLimiter

app = FastAPI()

limiter = RateLimiter(
    max_requests=5,
    window_seconds=30,
    trusted_proxies=["10.0.0.0/8", "127.0.0.1"],
    max_entries=10_000,
)

# Race-free per-route custom key decorator
@app.post("/api/action")
@limiter.limit(key=lambda req: req.headers.get("X-API-Key", req.client.host))
async def api_action(request: Request):
    return {"status": "ok"}

ui = RefastApp(title="Rate Limited Refast App")

@ui.page("/")
async def home(ctx: Context):
    if ctx.request:
        allowed, info = await limiter.is_allowed(ctx.request)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded. Try again in {info['reset']} seconds.",
            )

    return Column(
        class_name="p-8 h-screen",
        align="center",
        justify="center",
        children=[
            Heading("Rate Limited Page"),
            Text("Reloading too frequently triggers a 429 response."),
        ],
    )

app.include_router(ui.router)
```

---

## Input Sanitization

`InputSanitizer` uses the Rust-backed HTML5 parser **`nh3`** rather than fragile regexes to neutralize XSS payloads, including nested/malformed tags, event handlers (`onload`, `onerror`), and obfuscated URL schemes (`javascript:`, `java\tscript:`, `vbscript:`, `data:text/html`).

- **Honors `allowed_tags`**: Pass `SanitizeConfig(allowed_tags=["b", "i", "a"])` to preserve a safe subset of HTML while stripping dangerous tags (`script`, `style`, `iframe`, `object`, `embed`, etc.) and unsafe attributes/URLs.
- **Pre-Escape `max_length`**: Truncates plain text *before* `html.escape()` (and never splits HTML entities) so entity strings like `&amp;` are never corrupted.
- **`@sanitize` Decorator**: Recursively sanitizes `str`, `dict`, `list`, `tuple`, and Pydantic `BaseModel` arguments (preserving non-string primitives).

### Example with Schema Validation & `@sanitize`

```python
from pydantic import BaseModel
from fastapi import FastAPI
from refast import RefastApp, Context
from refast.components import Column, Heading, Form, Input, Button, Text
from refast.security import InputSanitizer, SanitizeConfig, sanitize

app = FastAPI()
ui = RefastApp(title="Sanitized Profile App")

# Rich text subset sanitizer using nh3
rich_sanitizer = InputSanitizer(
    SanitizeConfig(allowed_tags=["b", "i", "em", "strong", "a"], max_length=500)
)

# Schema validation inside a Refast callback
PROFILE_SCHEMA = {
    "display_name": {
        "type": "string",
        "required": True,
        "max_length": 50,
        "sanitize_html": True,
    },
    "bio": {
        "type": "string",
        "max_length": 200,
        "sanitize_html": True,
    },
}

async def handle_submit(ctx: Context):
    try:
        clean_data = InputSanitizer.validate(ctx.event_data, PROFILE_SCHEMA)
    except ValueError as err:
        await ctx.show_toast(f"Validation Error: {err}", variant="destructive")
        return

    ctx.state["display_name"] = clean_data["display_name"]
    ctx.state["bio"] = clean_data["bio"]
    await ctx.show_toast("Profile updated securely!", variant="success")
    await ctx.refresh()

# Automatic sanitization of Pydantic models, dicts, lists, and strings
class CommentPayload(BaseModel):
    author: str
    body: str

@app.post("/api/comments")
@sanitize
async def post_comment(payload: CommentPayload):
    # payload.author and payload.body are already sanitized
    return {"author": payload.author, "body": payload.body}
```

---

## Content Security Policy (CSP)

A Content Security Policy restricts which scripts, styles, images, and network connections the browser may load.

`ContentSecurityPolicy.for_refast(nonce=...)` builds a hardened policy tailored for Refast:
- **`script-src`**: Uses `'self' 'nonce-<nonce>'` (no `'unsafe-inline'`) whenever a per-request nonce is supplied by `SecurityMiddleware`.
- **`style-src`**: Retains `'self' 'unsafe-inline'` so React inline `style` props and UI primitives (Radix UI, Sonner toasts) render without CSP violations.
- **Hardened Directives**: Always sets `base-uri 'self'`, `object-src 'none'`, and `form-action 'self'`.
- **Header Injection Validation**: All directive tokens, `report_uri`, `report_to`, and nonces are validated to reject control characters, whitespace, semicolons, and commas.
- **Route-Explicit CSP Preservation**: If a route sets its own `Content-Security-Policy` header (such as `Content-Security-Policy: sandbox` on inline `/api/file/{id}` responses), `SecurityMiddleware` preserves it rather than overwriting it.

### Customizing CSP with Per-Request Nonces

When you pass a custom `ContentSecurityPolicy` to `SecurityMiddleware`, the middleware calls `csp.with_nonce(nonce)` on each HTTP request so your custom policy automatically receives the per-request script nonce without mutating the shared template:

```python
from fastapi import FastAPI
from refast import RefastApp, Context
from refast.components import Column, Heading, Text
from refast.security import SecurityMiddleware, ContentSecurityPolicy

app = FastAPI()

custom_csp = ContentSecurityPolicy.for_refast()
custom_csp.img_src.append("https://images.unsplash.com")

app.add_middleware(
    SecurityMiddleware,
    secret_key="my-secret-key-change-in-production",
    csp=custom_csp,
)

ui = RefastApp(title="CSP Protected Refast App")

@ui.page("/")
def home(ctx: Context):
    return Column(
        class_name="p-8",
        children=[
            Heading("CSP Configured"),
            Text("Scripts require a per-request nonce; images allow images.unsplash.com."),
        ],
    )

app.include_router(ui.router)
```

---

## Callback Security & Input Validation

Callbacks registered via `ctx.callback(...)` are stored server-side per WebSocket connection in a `RegisteredCallback` record:

1. **Server-Pinned `bound_args`**: Static keyword arguments passed to `ctx.callback(fn, item_id=42)` are pinned on the server and merged **last** when dispatching — client WebSocket frames can never overwrite them.
2. **`props` Allowlist Filtering**: When `props=[...]` is specified, only client-supplied keys matching the declared prop names or regex patterns are forwarded to your handler.
3. **Cached Pydantic `TypeAdapter` Validation**: Every typed parameter on your callback — primitives (`int`, `float`, `bool`), generics (`list[int]`), unions (`str | None`), and Pydantic `BaseModel` subclasses — is automatically validated via cached Pydantic `TypeAdapter`s before your function executes.

<Warning>
Even though server-pinned `bound_args` cannot be modified by clients, any values arriving from `props=[...]` or `ctx.event_data` are untrusted client input, and a user may still replay a legitimate callback ID after their permissions change. Always perform authorization checks inside sensitive callbacks.
</Warning>

### Guidelines for Callback Security

#### A. Perform Access Control (Authorization)
Always verify that the authenticated user in `ctx.session` is still authorized to mutate or access the target resource.

```python
async def delete_item(ctx: Context, item_id: int):
    user_id = ctx.session.get("user_id")
    if not user_id:
        await ctx.show_toast("Authentication required", variant="destructive")
        return

    item = await db.get_item(item_id)
    if not item or item.owner_id != user_id:
        await ctx.show_toast("Access denied", variant="destructive")
        return

    await db.delete_item(item_id)
```

#### B. Validate Form Payloads with Pydantic
Use Pydantic models either directly as a typed callback parameter or explicitly against `ctx.event_data`:

```python
from pydantic import BaseModel, EmailStr, Field, ValidationError

class MessageForm(BaseModel):
    recipient_email: EmailStr
    body: str = Field(min_length=1, max_length=500)

async def send_message(ctx: Context):
    try:
        form = MessageForm(**ctx.event_data)
    except ValidationError as err:
        errors = {e["loc"][0]: e["msg"] for e in err.errors()}
        ctx.state["form_errors"] = errors
        await ctx.refresh()
        return

    await email_service.send(form.recipient_email, form.body)
```

#### C. Enforce Domain Boundaries on Typed Parameters
Refast automatically validates parameter types (e.g., rejecting `"abc"` for `page_num: int`), so your handler only needs to check business-domain bounds:

```python
async def select_page(ctx: Context, page_num: int):
    if page_num < 1 or page_num > 1000:
        await ctx.show_toast("Invalid page parameter", variant="destructive")
        return

    ctx.state["current_page"] = page_num
    await ctx.refresh()
```

### Complete Callback Security Example

```python
from pydantic import BaseModel, Field, ValidationError
from refast import RefastApp, Context
from refast.components import Column, Heading, Form, Input, Button
from refast.security import InputSanitizer

class BioUpdateModel(BaseModel):
    bio_text: str = Field(min_length=5, max_length=100)

async def update_bio_callback(ctx: Context, target_user_id: int):
    # 1. Verify authenticated user from the signed server-side session
    logged_user_id = ctx.session.get("user_id")
    if not logged_user_id:
        await ctx.show_toast("You must be logged in.", variant="destructive")
        return

    # 2. Defense-in-depth authorization check (target_user_id is server-pinned,
    #    but verify the session hasn't changed or been revoked)
    if logged_user_id != target_user_id:
        await ctx.show_toast("Access denied.", variant="destructive")
        return

    # 3. Validate client form payload
    try:
        form = BioUpdateModel(bio_text=ctx.event_data.get("bio", ""))
    except ValidationError as err:
        await ctx.show_toast(f"Input Error: {err.errors()[0]['msg']}", variant="destructive")
        return

    # 4. Sanitize and persist
    clean_bio = InputSanitizer().sanitize(form.bio_text)
    await db.save_bio(logged_user_id, clean_bio)
    await ctx.show_toast("Bio updated successfully!", variant="success")
    await ctx.refresh()

ui = RefastApp(title="Profile App", secret_key="change-me-in-production")

@ui.page("/profile")
def profile_page(ctx: Context):
    user_id = ctx.session.get("user_id", 42)
    return Column(
        class_name="p-8 max-w-md mx-auto",
        children=[
            Heading("Edit Profile Bio"),
            Form(
                # target_user_id is server-pinned and cannot be altered by client frames
                on_submit=ctx.callback(update_bio_callback, target_user_id=user_id),
                children=[
                    Input(name="bio", placeholder="Tell us about yourself...", type="text"),
                    Button("Save", type="submit", class_name="mt-4"),
                ],
            ),
        ],
    )
```

---

## Next Steps

- [Sessions](/docs/advanced/sessions) — Signed cookies, WebSocket session persistence, and Redis stores
- [Callbacks & Events](/docs/concepts/callbacks) — Bound args, typed validation, and event listeners
- [File Transfers](/docs/concepts/file-transfers) — Streaming upload limits and sandboxed inline serving
"""
