"""Markdown — /docs/components/markdown."""

from typing import Any

from refast import Context
from docs.pages.components.common import render_doc_page
from refast.components import (
    Badge,
    Button,
    Heading,
    Markdown,
    Row,
)

PAGE_METADATA = {
    "title": "Markdown",
    "route": "/docs/components/markdown",
    "icon": "file-text",
    "group": "Typography",
    "order": 5,
}

PAGE_TITLE = PAGE_METADATA["title"]
PAGE_ROUTE = PAGE_METADATA["route"]


async def handle_click(ctx: Context):
    count = ctx.store.local.get("click_count", 0) + 1
    ctx.store.local["click_count"] = count
    await ctx.show_toast(f"Custom component button clicked {count} times!", variant="success")
    await ctx.refresh()


def render(ctx: Context):

    if "click_count" not in ctx.store.local:
        ctx.store.local["click_count"] = 0
    click_count = ctx.store.local["click_count"]

    def make_badge(label: str, variant: str = "default"):
        return Badge(children=label, variant=variant)

    def make_button(label: str):
        return Button(label, on_click=ctx.callback(handle_click))

    def make_button_row(children: Any):
        return Row(
            class_name="flex flex-row gap-2 items-center p-2 border rounded bg-muted/10 my-2",
            children=children
        )

    custom_tags = {
        "StatusBadge": make_badge,
        "ClickButton": make_button,
        "ButtonRow": make_button_row,
    }

    demo_content = f"""
### Live Custom Tags Demo

Below is a live render of interactive Refast components embedded directly inside this Markdown block:

* **Self-closing tag with attributes:** A warning label: <StatusBadge label="Warning" variant="warning" />
* **State & callback binding:** <ClickButton label="Click Me" /> (Clicked **{click_count}** times)

**Container tags (horizontal row of buttons):**
<ButtonRow>
  <ClickButton label="Row Button 1" />
  <ClickButton label="Row Button 2" />
</ButtonRow>

---
"""

    sections = [
        Markdown(content=INTRO, enable_latex=True),
        Markdown(content=SHOWCASE, enable_latex=True),
        Heading("Custom Tags Demo", level=2, class_name="mt-8 mb-4"),
        Markdown(content=demo_content, custom_tags=custom_tags),
        Markdown(content=CUSTOM_COMPONENTS_DOC),
    ]
    return render_doc_page(
        ctx,
        title=PAGE_TITLE,
        route=PAGE_ROUTE,
        sections=sections,
        reference=REFERENCE,
    )


INTRO = """
Rich text rendering with **GitHub Flavored Markdown** (GFM), syntax-highlighted
code blocks, tables, task lists, and KaTeX math.

```python
from refast.components import Markdown

Markdown(content=\"\"\"
# Hello World

This is **bold** and *italic* text.

```python
print("Hello!")
```
\"\"\")
```
"""

SHOWCASE = r"""
## Showcase

Below is a live render of various Markdown features:

---

### Text Formatting

Regular text, **bold**, *italic*, ~~strikethrough~~, and `inline code`.

> Blockquote: "Design is not just what it looks like and feels like. Design is how it works."
> — Steve Jobs

---

### Headings

# Heading 1
## Heading 2
### Heading 3
#### Heading 4

---

### Lists

**Unordered:**
- Item one
- Item two
  - Nested item
  - Another nested item
- Item three

**Ordered:**
1. First step
2. Second step
3. Third step

**Task list:**
- [x] Install Refast
- [x] Create your first page
- [ ] Deploy to production

---

### Code Block

```python
from refast import RefastApp, Context
from refast.components import Container, Heading, Button

ui = RefastApp(title="My App")

@ui.page("/")
def home(ctx: Context):
    return Container(
        class_name="p-8",
        children=[
            Heading("Welcome", level=1),
            Button("Click me"),
        ],
    )
```

---

### Table

| Component | Category | Interactive |
|-----------|----------|-------------|
| `Button` | Actions | ✓ |
| `Input` | Forms | ✓ |
| `Markdown` | Typography | — |
| `Card` | Containers | — |

---

### Math (KaTeX)

Inline math: $E = mc^2$

Block math:

$$
\int_{-\infty}^{\infty} e^{-x^2}\, dx = \sqrt{\pi}
$$

The quadratic formula: $x = \dfrac{-b \pm \sqrt{b^2 - 4ac}}{2a}$
"""

CUSTOM_COMPONENTS_DOC = """
## Custom Components (Custom Tags)

Refast's `Markdown` component allows you to embed **interactive Refast components** directly inside standard Markdown text blocks using HTML-like tags (e.g. `<MyTag />` or `<MyContainer>content</MyContainer>`).

### How It Works

1. **Register Tag Callables**: Pass a dictionary of `custom_tags` to the `Markdown` component.
   - The key is the tag name. It **must** start with an uppercase letter (e.g., `StatusBadge`, `ActionButton`).
   - The value is a Python callable (a function or class constructor) that returns a Refast `Component`.
2. **Pydantic Validation & Coercion**: When Refast encounters a registered tag in the Markdown content, it extracts the attributes and passes them to your callable. Arguments are validated and coerced (e.g. string numbers like `"42"` to `int`/`float`, or string values to `Enum` types) using Pydantic validation based on the callable's signature.
3. **Container Tags**: If a tag is used as a container (e.g. `<MyCard>Some text</MyCard>`) and the registered callable accepts a parameter named `children` or `content`, Refast automatically parses the inner content and passes it in (either as a nested `Markdown` component or a raw string).
4. **Interactive Callbacks**: Since these are full Refast components, you can hook them up to Python callbacks using `ctx.callback(...)`.

### Simple Example

Here is how you define and use custom tags:

```python
from typing import Any, Literal
from refast import Context
from docs.pages.components.common import render_doc_page
from refast.components import Badge, Button, Markdown, Row

# 1. Define a module-level callback
async def increment_counter(ctx: Context):
    ctx.store.local["counter"] = ctx.store.local.get("counter", 0) + 1
    await ctx.show_toast("Incremented counter!")
    await ctx.refresh()

# 2. Inside your page handler
def my_page(ctx: Context):
    # Setup state
    counter_val = ctx.store.local.get("counter", 0)

    # Define tag factory callables
    def make_badge(label: str, variant: Literal["default", "secondary", "destructive"] = "default"):
        return Badge(children=label, variant=variant)

    def make_button(label: str):
        return Button(label, on_click=ctx.callback(increment_counter))

    def make_button_row(children: Any):
        return Row(
            class_name="flex flex-row gap-2 items-center p-2 border rounded bg-muted/10 my-2",
            children=children
        )

    # Register the tags
    custom_tags = {
        "StatusBadge": make_badge,
        "ClickButton": make_button,
        "ButtonRow": make_button_row,
    }

    markdown_text = f\"\"\"
# Welcome to my page

Current status: <StatusBadge label="Beta" variant="secondary" />

Click the button below to update:
<ClickButton label="Click Me" />

Total Clicks: **{counter_val}**

Or use a container tag to group buttons horizontally:
<ButtonRow>
  <ClickButton label="Yes" />
  <ClickButton label="No" />
</ButtonRow>
\"\"\"

    return Markdown(content=markdown_text, custom_tags=custom_tags)
```
"""

REFERENCE = r"""
## Props

| Prop | Type | Default | Description |
|------|------|---------|-------------|
| `content` | `str` | *(required)* | Markdown string to render |
| `allow_html` | `bool` | `False` | Allow sanitized raw HTML inside markdown (always filtered by `rehype-sanitize`) |
| `enable_mermaid` | `bool` | `False` | Enable Mermaid diagram rendering for fenced blocks (`securityLevel: 'strict'` + `DOMPurify`) |
| `enable_latex` | `bool` | `False` | Enable LaTeX / KaTeX math rendering (`$..$` and `$$..$$`); loads KaTeX on demand |
| `custom_tags` | `dict[str, Callable[..., Component]] \| None` | `None` | Mapping of uppercase tag names to Python callables returning a `Component` |
| `allowed_components` | `list[str] \| None` | `None` | Optional allowlist restricting which registered Refast component tags may render inline in Markdown |
| `id` | `str \| None` | `None` | Unique element ID |
| `class_name` | `str` | `""` | Extra Tailwind classes on the wrapper |

## Security & Hardening

`Markdown` is designed to render untrusted or LLM-generated text safely by default:

- **No Automatic Raw HTML on Lowercase Tags**: When `allow_html=False`, lowercase HTML tags (such as `<input>`, `<svg>`, or `<img>`) never trigger `rehype-raw` parsing — only explicit PascalCase Refast custom tags or server-generated `custom_tags` placeholders outside code blocks are parsed.
- **Always-Chained `rehype-sanitize`**: Whenever `rehype-raw` is enabled (whether via `allow_html=True` or custom tags), `rehype-sanitize` is always chained immediately after it to strip `<script>`, inline event handlers, and unsafe URL schemes (`javascript:`, `vbscript:`, `data:`).
- **Dangerous Components & Props Blocked**: Inline Markdown component resolution blocks high-risk components (such as `Iframe`) and dangerous props (`on*` handlers, `dangerouslySetInnerHTML`, prototype keys). Pass `allowed_components=["Badge", "Alert"]` to narrow the set of permitted inline components even further.
- **Code-Block Masking**: Fenced code blocks and inline code spans are masked before `custom_tags` parsing, so example tags like `<StatusBadge />` inside documentation or LLM code blocks are rendered verbatim as code.
- **Hardened Mermaid Diagrams**: When `enable_mermaid=True`, Mermaid initializes with `securityLevel: 'strict'`, sanitizes rendered SVG output with `DOMPurify`, and recovers gracefully from incomplete/invalid diagram syntax during streaming.

## Features

- **GFM** — GitHub Flavored Markdown: tables, strikethrough, task lists
- **Syntax highlighting** — fenced code blocks with language detection and plain-HTTP copy fallback
- **KaTeX math** — inline `$...$` and block `$$...$$` LaTeX (when `enable_latex=True`)
- **Mermaid diagrams** — fenced `mermaid` blocks (when `enable_mermaid=True`)
- **Custom Tags** — embed interactive Python-backed Refast components inside Markdown text

## Notes

- Keep `allow_html=False` (default) for untrusted user input or LLM output.
- Use `allowed_components=[...]` when rendering semi-trusted Markdown that should only embed a curated subset of UI components.
"""

