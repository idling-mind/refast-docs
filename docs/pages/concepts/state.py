"""State & Store — /docs/concepts/state."""

from refast.components import Container, Heading, Separator

from ..utils import render_markdown_with_demo_apps

PAGE_TITLE = "State & Store"
PAGE_ROUTE = "/docs/concepts/state"


def render(ctx):
    """Render the state and store concept page."""
    from docs.app import docs_layout

    content = Container(
        class_name="max-w-4xl mx-auto p-6",
        children=[
            Heading(PAGE_TITLE, level=1),
            Separator(class_name="my-4"),
            render_markdown_with_demo_apps(CONTENT, locals()),
        ],
    )
    return docs_layout(ctx, content, PAGE_ROUTE)


CONTENT = r"""
## Overview

Refast gives you two complementary state layers:

- `ctx.state`: server-side, per-WebSocket-session state for app logic and UI rendering
- `ctx.store`: browser storage (`localStorage` + `sessionStorage`) for values that should survive refreshes

Use both intentionally: keep authoritative runtime state on the server, and persist user/device preferences in browser storage.

## Basic Usage

```python
# Server-side state (per connection): methods, brackets, or attribute access
ctx.state.set("counter", 0)
ctx.state["counter"] = 42
ctx.state.counter += 1
count = ctx.state.counter

# Browser store (persists client-side)
ctx.store.local.set("theme", "dark")
ctx.store.session.set("draft", "hello")
ctx.store.local["theme"] = "light"
```

## Detailed API

### `ctx.state`

| Method / Operation | Description |
|---|---|
| `state.get(key, default)` | Get value with default |
| `state.set(key, value)` | Set one value |
| `state.update(dict)` | Set multiple values |
| `state.pop(key, default)` | Remove and return a key |
| `state.clear()` | Remove all keys |
| `state.keys()`, `values()`, `items()` | Return state keys, values, or pairs |
| `state.to_dict()` | Deep-copied snapshot of state |
| `state["key"] = value` | Bracket assignment (works for any key name) |
| `state.key` / `state.key = value` | Direct attribute access (`ctx.state.count += 1`) |
| `async with state.lock():` | Acquire the per-state `asyncio.Lock` |
| `async with state.atomic() as s:` | Async context manager locking and yielding `state` |

#### Attribute Access & Deep-Copy Isolation

`State` supports attribute-style reads, writes, and deletion (`ctx.state.count += 1`, `del ctx.state.draft`) in addition to dict methods and bracket notation. To avoid shadowing built-in methods like `get` or `update`, use bracket syntax (`ctx.state["get"]`) if a key shares a method name.

Both `State(initial)` and `ctx.state.to_dict()` **deep-copy** their data, preventing accidental shared-reference mutations across requests or snapshots.

#### Concurrency Locking (`lock()` / `atomic()`)

When concurrent async callbacks or background tasks perform read-modify-write updates on `ctx.state` across `await` boundaries, guard the critical section with `ctx.state.lock()` or `ctx.state.atomic()`:

```python
async def deposit(ctx, amount: int):
    async with ctx.state.atomic() as state:
        current = state.get("balance", 0)
        new_balance = await ledger.apply(current, amount)
        state.balance = new_balance
```

### `ctx.store.local` and `ctx.store.session`

| Method | Description |
|---|---|
| `get(key, default)` | Read cached value |
| `set(key, value)` | Set one key (preserves exact `str` vs JSON types) |
| `set_many(dict)` | Set multiple keys |
| `delete(key)` | Remove key |
| `clear()` | Remove all keys |
| `get_all()` | Deep-copied dict of all key-values |
| `keys()`, `values()`, `items()` | Collection helpers |
| `await ctx.store.sync()` | Pull latest values from browser (serialized per context) |

`ctx.store.local` maps to `localStorage` and `ctx.store.session` maps to `sessionStorage`.

#### Encrypted Browser Storage (`encrypt=True`)

When creating a `LocalStorage` or `SessionStorage` store with `encrypt=True`, Refast applies **authenticated encryption** (HMAC-SHA256 CTR + Encrypt-then-MAC with Associated Data binding the storage type and key name to prevent cross-key swapping). Encryption requires `RefastApp(secret_key=...)` (or an explicit `secret_key` argument) and raises `ValueError` if no secret key is configured.

#### Exact Type Preservation, Serialized Sync & Private-Mode Fallback

- **Exact `str` / JSON Type Preservation**: Values such as `"123"`, `"true"`, or `"null"` round-trip as Python `str` instead of being coerced into `int`, `bool`, or `None` when deserialized from browser storage.
- **Serialized `await ctx.store.sync()`**: Concurrent calls to `ctx.store.sync()` are serialized so overlapping browser resync messages cannot race or lose updates.
- **In-Memory Browser Fallback**: In private browsing modes or sandboxed iframes where `window.localStorage` or `window.sessionStorage` throws `SecurityError` or `QuotaExceededError`, the Refast client automatically falls back to an in-memory map so components and stores keep working without crashing.

## `ctx.refresh()` and `target_id`

`ctx.refresh()` supports two modes:

```python
# Full page refresh for current route fallback
await ctx.refresh()

# Refresh a specific route
await ctx.refresh(path="/docs/concepts/state")

# Targeted refresh: replace only one component subtree
await ctx.refresh(target_id="counter-panel")
```

When `target_id` is provided, Refast re-renders the page on the server, finds that component by id, and sends a targeted `replace` update only for that node.

If the id is missing or not present in the freshly rendered tree, no targeted update is sent.

## Why component IDs matter for partial refresh

To avoid broad re-renders, assign stable `id` values to the component you intend to refresh and to important parent containers you may update later.

```python
from refast.components import Button, Container, Heading, Text

@ui.page("/")
def home(ctx):
    count = ctx.state.get("count", 0)
    return Container(
        id="page-root",
        children=[
            Heading("Counter", id="counter-title", level=2),
            Container(
                id="counter-panel",
                children=[Text(f"Count: {count}", id="counter-value")],
            ),
            Button("+1", on_click=ctx.callback(increment)),
        ],
    )

async def increment(ctx):
    ctx.state.set("count", ctx.state.get("count", 0) + 1)
    await ctx.refresh(target_id="counter-panel")
```

Why this helps:

- Only `counter-panel` is replaced, so unrelated inputs and focus are preserved.
- Stable parent ids (like `page-root`) enable future targeted operations (`append`, `prepend`, `update_props`) without falling back to full-page patterns.
- If ids are missing, you usually have to refresh a larger subtree (or the whole page), which is more disruptive.

## Patterns & Best Practices

- Use `ctx.state` for server-owned logic (workflow steps, computed UI state, permissions).
- Use `ctx.store.local` for durable preferences (theme, table settings, dismissed banners).
- Use `ctx.store.session` for per-tab temporary data (drafts, wizard progress).
- Keep ids deterministic for components that need targeted refresh/update behavior.
- Prefer `ctx.refresh(target_id=...)` for localized visual changes.

## State vs Store

| | `ctx.state` | `ctx.store.local` / `ctx.store.session` |
|---|---|---|
| **Location** | Server (Python process) | Browser storage |
| **Lifetime** | WebSocket session | Across refreshes (`local`), until tab closes (`session`) |
| **Scope** | Single connection/tab | Browser origin (`local`) or single tab (`session`) |
| **Best for** | Runtime UI/app logic | Persistence and user preferences |
| **Sync behavior** | Immediate in memory | Cached in Python, optionally refreshed via `await ctx.store.sync()` |

## Important Notes

- `ctx.state` is reset when the WebSocket session ends (tab close/reload/disconnect).
- State is not shared between tabs unless you explicitly broadcast and synchronize.
- Store writes are queued and synced to browser automatically after updates.
- Call `await ctx.store.sync()` before reading values that may have changed directly in JavaScript.
- `ctx.refresh(target_id=...)` only updates that component subtree when the id exists in the latest render.

## Next Steps

- [Callbacks](/docs/concepts/callbacks) — Triggering updates and passing prop values
- [DOM Updates](/docs/concepts/updates) — Pushing changes to the UI
- [Routing & Navigation](/docs/concepts/routing) — How refresh and navigation interact
"""
