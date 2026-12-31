# Icon Display

How icons are rendered in viewer columns.

## Table of Contents

- [TODO](#todo)
- [Single-Image Columns](#single-image-columns)
- [Multi-Image Columns](#multi-image-columns)
- [Category Icons Column](#category-icons-column)
- [Icon Normalization](#icon-normalization)
- [Icon System API](#icon-system-api)
- [Image List Cache](#image-list-cache)
- [Synthetic Icons](#synthetic-icons)
- [Fallback Icon](#fallback-icon)
- [Tray Icons](#tray-icons)
- [File Reference](#file-reference)
- [See Also](#see-also)

---

## TODO

Nothing to do.

---

## Single-Image Columns

Most columns display one icon per cell (subject, status, attachments, notes).
The Column class holds an `image_indices_callback` that returns a dict mapping
item states (normal/expanded) to image list indices. During refresh, the
tree control calls the adapter which calls the column callback, then sets
the image on the tree item. HyperTreeList's PaintItem reads the stored
image index and draws it.

---

## Multi-Image Columns

Some columns display multiple icons side by side in a single cell. The
Column class accepts a `multi_image_indices_callback` that returns a list of
image indices. The tree refresh checks the adapter for multi-image columns
first; if true, stores the list on the tree item via `SetImages`. PaintItem
checks for multi-images before single images and draws each icon at
successive x positions, spaced by icon width + 1 pixel.

A column with `multi_image_indices_callback` reports `has_images() == True`
so the existing image refresh path includes it without needing separate
column scanning.

---

## Category Icons Column

Displays icons for all categories assigned to a task, sorted by category
style priority descending.

The column subscribes to category add/remove events; a category's icon
change redraws the rows of its tasks, which the category names in its
`effective.icon` event. When refreshed, the callback sorts the task's
categories by `style_priority()`, collects each category's
`effective_icon()`, and maps the icon names to image list indices. No
domain Attribute is needed: icons are computed on demand, same pattern
as the categories column's text render.

---

## Icon Normalization

Icon names are normalized (deprecated → modern, duplicate → target) at
multiple hook points. The goal is to convert once at the earliest boundary
so the domain model and settings always store current names.

### Normalization types

| Type | Source | Example |
|------|--------|---------|
| Deprecated | `_DEPRECATED_ICONS` in `icon_library.py` | `clock_icon` → `nuvola_apps_clock` |
| Duplicate | `IconCatalog._duplicates` | theme duplicate → primary icon ID |

### Hook points

| Hook point | When | Source | Normalizes | Location |
|------------|------|--------|------------|----------|
| XML reader `__parse_icon` | .tsk file load | data file | `icon_catalog.normalize_icon_id()` | `reader.py` |
| Object constructor | object creation | data file | `icon_catalog.normalize_icon_id()` | `object.py` |
| `set_icon_id()` | icon assignment | icon picker | `icon_catalog.normalize_icon_id()` | `object.py` |
| Settings `_upgraded()` | ini file load | settings file | `icon_catalog.normalize_icon_id()` | `settings.py` |
| `icon_catalog.get_icon()` | read time | any | logging safety check, but should never get here | `icon_library.py` |

### Design

The first four hook points are the **primary normalization** — they convert
icon names at the input boundary (file load, user assignment, settings read).
`icon_catalog.get_icon()` calls `normalize_icon_id()` as a safety net, but this
should never trigger in normal operation — if it does, it means a hook point
was missed. The data should be fixed at the source.

---

## Icon System API

### Icon (`icon_library.py`)

One icon — metadata + path resolution + bitmap loading. All icons in the
catalog are `Icon` instances regardless of theme. Synthetic icons hold a
`SyntheticIconGenerator` instance (`_synthetic_icon_generator`):

- `get_bitmap(size)`: if `theme == "synthetic"`, calls `_synthetic_icon_generator.render_bitmap(size)`; otherwise loads from file
- `get_cursor(window=None)`: if `theme == "synthetic"`, calls `_synthetic_icon_generator.render_cursor(size)`; otherwise errors
- The `SyntheticIconGenerator` errors if the wrong render method is called for its route type

| Member | Type | Returns / Description |
|--------|------|----------------------|
| `.context` | attr | `str` — XDG context id |
| `.context_label` | attr | `str` — "Applications", "Actions" |
| `.file` | attr | `str` — filename (empty for synthetic) |
| `.hints` | attr | `list` — search hints |
| `.icon_id` | attr | `str` — unique identifier |
| `.label` | attr | `str` — display name |
| `.theme` | attr | `str` — theme name (e.g. "nuvola", "taskcoach", "synthetic") |
| `.theme_label` | attr | `str` — display name for theme |
| `._synthetic_icon_generator` | attr | `SyntheticIconGenerator or None` — set for synthetic icons only |
| `.sizes` | property | `list[int]` — sorted available sizes |
| `.get_bitmap(size)` | method | `Bitmap or None` — If synthetic, calls `.render_bitmap()`, otherwise loads from file |
| `.get_cursor(window=None)` | method | `Cursor or None` — synthetic icons only: `render_cursor()`, at 16 pixels whatever the window's scale factor |
| `.get_wx_icon(size)` | method | `wx.Icon or None` — bitmap with alpha-to-mask |
| `.get_icon_bundle()` | method | `IconBundle` — all available sizes via `self.sizes` |
| `.path(size)` | method | `str or None` — absolute file path; logs error + returns None for synthetic |

### IconCatalog (`icon_library.py`)

Registry — store, retrieve, load themes, resolve duplicates.

| Member | Type | Returns / Description |
|--------|------|----------------------|
| `.__init__()` | method | Creates `_icons` and `_duplicates` dicts. No icon data loaded until `_load_all_themes()`. |
| `._icons` | attr | `dict` — `icon_id → Icon`, primary backing store for all registered icons |
| `._duplicates` | attr | `dict` — `duplicate_id → target_id`, maps duplicate icon IDs to their primary icon |
| `.__len__()` | method | `int` — number of registered icons (used by init log message) |
| `.get_bitmap(icon_id, size)` | method | `Bitmap or NullBitmap` — convenience: get_icon + get_bitmap + fallback |
| `.get_cursor(icon_id, window=None)` | method | `Cursor or None` — convenience: get_icon + get_cursor |
| `.get_icon(icon_id)` | method | `Icon or None` — normalizes as safety net, then simple lookup |
| `.get_wx_icon(icon_id, size)` | method | `wx.Icon or NullIcon` — get_icon + get_wx_icon + fallback |
| `.get_icon_bundle(icon_id)` | method | `IconBundle` — convenience: get_icon + get_icon_bundle, empty bundle if not found |
| `.get_path(icon_id, size)` | method | `str or None` — convenience: get_icon + path |
| `.viewer_icon_ids()` | method | `list[str]`: icon IDs for the icon picker (non-synthetic) |
| `.normalize_icon_id(icon_id)` | method | `str` — resolve deprecated then duplicate, logs each, returns id unchanged if no match |
| `._load_all_themes()` | method | File-based themes from icons_parsed.py + synthetic icons |
| `._load_synthetic_icons()` | method | Create synthetic `Icon` + `SyntheticIconGenerator` instances from `get_icon_defs()` |
| `._load_theme(theme)` | method | Load one theme's icons from icons_parsed.py |
| `._load_theme_catalog()` | method | `list[str]` — active file-based themes from JSON (excludes synthetic) |
| `._normalize_deprecated(icon_id)` | method | `str` — deprecated → modern, logs if converted, returns id unchanged if no match |
| `._normalize_duplicate(icon_id)` | method | `str` — duplicate → primary, logs if converted, returns id unchanged if no match |
| `._get_fallback_icon(icon_id)` | method | `Icon or None` — returns fallback icon, logs CRITICAL if icon_id is itself the fallback or fallback missing |
| `._fallback_bitmap(icon_id, size)` | method | `Bitmap or NullBitmap` — get bitmap from fallback icon, logs all failures |
| `._fallback_wx_icon(icon_id, size)` | method | `wx.Icon or NullIcon` — get wx.Icon from fallback icon, logs all failures |
| `._register(icon)` | method | Add; log+drop on conflict |

See [Synthetic Icons](#synthetic-icons) for `SyntheticIconGenerator` and module-level API.

### Module-level (`icon_library.py`)

| Member | Description |
|--------|-------------|
| `LIST_ICON_SIZE` | `16` — standard icon size for lists, trees, menus, and picker |
| `NOTIFICATION_ICON_SIZE` | `32` — icon size for notifications |
| `_FALLBACK_ICON` | `"nuvola_mimetypes_core"` |
| `icon_catalog` | `IconCatalog` singleton |
| `init()` | Bootstrap: call `_load_all_themes()` |

---

## Image List Cache

Global owner of the single shared `wx.ImageList` for all viewers and the
icon picker. Icons are loaded lazily on first `get_index()` call — only icons
actually rendered get loaded. All consumers borrow the list via `SetImageList()`
(no ownership transfer), so destroying a viewer does not delete the shared list.
The icon picker uses this cache too, through `get_index()` and
`SetImageList()` like the viewers. Its list is virtual: only the rows
shown load their icons, which remain for the app lifetime.
`create_image_list()` in `gui/viewer/base.py` returns the shared list.

Created in `init()` after the catalog is loaded. The fallback icon is loaded
as the first entry during construction, so `get_index()` never returns -1 for
a missing icon — it returns the fallback index and logs an error instead.

### Module-level (`image_list_cache.py`)

| Member | Description |
|--------|-------------|
| `image_list_cache` | `ImageListCache` singleton |
| `init()` | Create the `image_list_cache` singleton. Call after `icon_library.init()`. |
| `__getattr__(name)` | Delegates attribute access to the singleton so callers can use the module directly. |

### `ImageListCache` (`image_list_cache.py`)

| Member | Type | Returns / Description |
|--------|------|----------------------|
| `.__init__(size=LIST_ICON_SIZE)` | method | Creates `wx.ImageList` at given size, loads fallback icon via `_init_fallback()` |
| `.size` | property | `int` — icon size in pixels (square). Set once at construction. |
| `.image_list` | property | `wx.ImageList` — the shared list. Pass to `widget.SetImageList()`. |
| `.get_index(icon_id)` | method | `int` — ImageList index for icon_id. Lazy: loads bitmap on first call, returns cached index on subsequent calls. On failure: logs error, returns fallback index. |
| `._init_fallback()` | method | Loads `_FALLBACK_ICON` as first ImageList entry. Logs CRITICAL on failure. Called by `__init__`. |
| `._index` | attr | `dict` — `icon_id → int` backing dict for `get_index()` and `__contains__()` |
| `._fallback_idx` | attr | `int` — ImageList index of fallback icon, or -1 if broken |
| `.__contains__(icon_id)` | method | `bool` — True if icon_id has been loaded |
| `.__len__()` | method | `int` — number of icons currently loaded |

### Lifecycle

```
icon_library.init()                              # loads catalog
image_list_cache.init()
  image_list_cache = ImageListCache()   # fallback loaded as index 0
  │
  ├─ Viewer A created
  │    widget.SetImageList(image_list_cache.image_list)     # borrow
  │    image_list_cache.get_index("nuvola_apps_knotes")    # lazy load → index 1
  │    image_list_cache.get_index("nuvola_actions_edit")   # lazy load → index 2
  │
  ├─ Viewer B created
  │    widget.SetImageList(image_list_cache.image_list)    # same list
  │    image_list_cache.get_index("nuvola_apps_knotes")    # cache hit → 1
  │
  ├─ File closed → viewers destroyed
  │    SetImageList = borrow, so image_list is NOT deleted
  │    image_list_cache stays alive, cache intact
  │
  ├─ New file opened → new viewers created
  │    widget.SetImageList(image_list_cache.image_list)    # same list, same indices
  │
  └─ App exit
       image_list_cache goes out of scope, wx.ImageList freed
```

### Caller patterns

```python
# In viewer create_widget — borrow the shared list:
widget.SetImageList(image_list_cache.image_list)              # tree viewers
widget.SetImageList(image_list_cache.image_list, wx.IMAGE_LIST_SMALL)  # list viewers

# Replaces all self.imageIndex["foo"] lookups:
image_list_cache.get_index("nuvola_apps_knotes")

# In image indices callbacks (called per row during render):
image_list_cache.get_index(item.shown_icon_id())
image_list_cache.get_index(task.status_icon_id())
```

---

## Synthetic Icons

Generated icons registered in the catalog as `Icon` instances with
`theme="synthetic"`. The caller doesn't know or care whether the icon is
file-loaded or synthetic — `icon_catalog.get_icon(icon_id).get_bitmap(size)` works
the same way for all icons.

### Callers

- **Status filter overlays** (`synthetic_hide_*`): `ViewerHideTasks` in
  `taskcoachlib/gui/uicommand/uicommand.py`, the toolbar buttons for
  hiding tasks by status, icon constructed as `"synthetic_hide_%s" % status_string`
- **DnD cursors** (`synthetic_dnd_cursor_*`): `_link_cursor()` and
  `_home_cursor()` in `taskcoachlib/widgets/draganddrop.py` call
  `icon_catalog.get_cursor()`
- **Not-allowed cursor** (`synthetic_cursor_not_allowed`): `not_allowed_cursor()` in
  `taskcoachlib/widgets/draganddrop.py`, for a refused drop and for a column border that cannot
  be dragged (`widgets/autowidth.py`, the bundled `hypertreelist.py` header). wx's no-entry
  cursor is X's skull wherever the cursor theme has no picture for it
- **Routing table SSOT**: `taskcoachlib/gui/icons/synthetic_icon_generator.py:23-33`
- **Icon registration**: `taskcoachlib/gui/icons/icon_library.py` `_load_synthetic_icons()` — creates `Icon` +
  `SyntheticIconGenerator` instances from `get_icon_defs()`

### Architecture

`_ROUTES` (module-level in `synthetic_icon_generator.py`) is the SSOT for what synthetic icons exist.
During `icon_catalog._load_all_themes()`, `_load_synthetic_icons()` calls
`get_icon_defs()` to get the metadata, then creates `Icon` instances
with `theme="synthetic"` and registers them — same pattern as all other themes.
The icon catalog creates and registers `Icon` instances.

`icon_catalog.get_icon(icon_id)` returns the `Icon`. `Icon.get_bitmap(size)` branches
on `self.theme` — for `"synthetic"`, calls `_synthetic_icon_generator.render_bitmap(size)`.
`Icon.get_cursor(window)` calls `.render_cursor()` on the instance for synthetic
icons, errors otherwise. Note: the `SyntheticIconGenerator` instance is created
in advance by `_load_synthetic_icons()` and stored on the `Icon`.

### SyntheticIconGenerator (`synthetic_icon_generator.py`)

| Member | Type | Returns / Description |
|--------|------|----------------------|
| `.__init__(icon_id)` | method | Stores icon_id, _last_base_icon_id=None, _bitmaps={} |
| `._bitmaps` | attr | `{size: Bitmap}` — per-instance cache |
| `._last_base_icon_id` | attr | `str or None` — cache invalidation key |
| `.icon_id` | attr | `str` — e.g. `"synthetic_hide_inactive"`, `"synthetic_dnd_cursor_link"` |
| `.render_bitmap(size)` | method | `Bitmap or None` — dispatches to bitmap route; logs error if cursor route |
| `.render_cursor(size)` | method | `Cursor or None` — dispatches to cursor route; logs error if bitmap route |
| `._compose(base_id, overlay_id, size)` | method | `Bitmap or None` — alpha-blend at half-size bottom-right |
| `._dnd_cursor_overlay(route, size)` | method | `Cursor or None` — catalog icon to cursor, cached (static source) |
| `._make_cursor(icon_id, size)` | method | `Cursor or None` — bitmap to cursor with centered hotspot |
| `._status_filter_overlay(route, size)` | method | `Bitmap or None` — reads settings, composes base + error overlay, caches |

### Module-level (`synthetic_icon_generator.py`)

| Member | Description |
|--------|-------------|
| `_ROUTES` | `dict` — routing table SSOT, `{icon_id: {"method": str, ...}}` |
| `get_icon_defs()` | Returns `_ROUTES` directly for catalog registration |

### Routing Table (`_ROUTES` — SSOT)

Each entry is `{icon_id: {"method": method_name, ...}}` with method-specific keys.

| icon_id | method | key | value |
|---------|--------|-----|-------|
| `synthetic_dnd_cursor_home` | `_dnd_cursor_overlay` | `icon_id` | `nuvola_places_user-home` |
| `synthetic_dnd_cursor_link` | `_dnd_cursor_overlay` | `icon_id` | `taskcoach_actions_link_icon` |
| `synthetic_cursor_not_allowed` | `_dnd_cursor_overlay` | `icon_id` | `noto-emoji_symbols_u1f6ab` |
| `synthetic_hide_active` | `_status_filter_overlay` | `option_id` | `activetasks` |
| `synthetic_hide_completed` | `_status_filter_overlay` | `option_id` | `completedtasks` |
| `synthetic_hide_duesoon` | `_status_filter_overlay` | `option_id` | `duesoontasks` |
| `synthetic_hide_inactive` | `_status_filter_overlay` | `option_id` | `inactivetasks` |
| `synthetic_hide_late` | `_status_filter_overlay` | `option_id` | `latetasks` |
| `synthetic_hide_overdue` | `_status_filter_overlay` | `option_id` | `overduetasks` |

### `_status_filter_overlay`

Composites a base status icon (from user settings) with a fixed error overlay
(`nuvola_status_dialog-error`) at half-size in the bottom-right corner.

- Base icon read from `settings.get("icon", param)` fresh each call
- Cached per-instance in `_last_base_icon_id` and `_bitmaps`
- Cache invalidated when base icon changes (live-check)
- NOT shown in the icon picker (no label/hints)

### `_dnd_cursor_overlay`

Creates a `wx.Cursor` from a catalog icon with centered hotspot. Used by
drag-and-drop in `draganddrop.py` as the operation badge cursor (link/home),
while HyperTreeList's `DragImage` separately shows the task icon + text ghost.
Cached per-instance in `_bitmaps` — source icon is static (from `_ROUTES`),
never invalidated.

**Important:** `Icon.get_cursor()` is currently restricted to synthetic cursor
icons — the else block logs an error for non-synthetic icons. However, any icon
could produce a cursor (bitmap → image → hotspot → `wx.Cursor`). Remove the
error and open the else block when needed. For now the error is a safety guard.

---

## Fallback Icon

When an icon ID is provided but loading fails (file missing, corrupt, or not in
the catalog), `nuvola_mimetypes_core` is returned instead of a null bitmap.
This prevents blank toolbar buttons, invisible tree icons, and crashes in
callers that require a valid bitmap.

**Constant:** `_FALLBACK_ICON = "nuvola_mimetypes_core"` — module-level in
`icon_library.py`.

**When it applies:**
- Icon not in the catalog, or without the size asked for
- Icon's PNG file missing
- Image file corrupt or unreadable
- Data icon (category/task) no longer found

**When it does NOT apply:**
- No icon specified (`icon_id` is empty/None) — intentional, returns NullBitmap

**Init-time verification:** `image_list_cache.init()`, called right
after `icon_library.init()`, loads the fallback icon as its first
entry. If it fails, a `CRITICAL` log message is emitted: the icon
system itself is broken.

**Recursion guard:** `_fallback_bitmap()` checks if the failing icon IS the
fallback icon. If so, it returns NullBitmap to avoid infinite recursion.

---

## Tray Icons

See [SYSTEM_TRAY.md — Platform Detection Flow](SYSTEM_TRAY.md#platform-detection-flow).

---

## File Reference

- Column class (single + multi image): `taskcoachlib/widgets/itemctrl.py`
- Viewer adapter: `taskcoachlib/gui/viewer/base.py`
- Tree refresh: `taskcoachlib/widgets/treectrl.py` (`_refresh_image`)
- HyperTreeList storage + painting: `taskcoachlib/patches/hypertreelist.py`
- Category icons column + callback: `taskcoachlib/gui/viewer/task.py`
- Synthetic icon composition + cache: `taskcoachlib/gui/icons/synthetic_icon_generator.py`
- Icon catalog + init + fallback: `taskcoachlib/gui/icons/icon_library.py`
- Toolbar: `taskcoachlib/gui/toolbar.py` (see [TOOLBAR.md](TOOLBAR.md))

---

---

## See Also

- [APPEARANCE_STYLES.md](APPEARANCE_STYLES.md) - Effective/derived icon SSOT
- [ICON_LIBRARY.md](ICON_LIBRARY.md) - Icon catalog and library
- [SYSTEM_TRAY.md](SYSTEM_TRAY.md) - System tray architecture (AppIndicator, wx.adv.TaskBarIcon)
- [TASK_STATUS.md](TASK_STATUS.md) - Status icons and appearance inheritance
