#!/usr/bin/env python3
"""MD View — a small GTK4/libadwaita Markdown viewer for Linux."""

import html
import os
import re
import sys
import unicodedata

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("WebKit", "6.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, WebKit  # noqa: E402

from markdown_it import MarkdownIt  # noqa: E402
from markdown_it.token import Token  # noqa: E402
from pygments import highlight as pyg_highlight  # noqa: E402
from pygments.formatters import HtmlFormatter  # noqa: E402
from pygments.lexers import get_lexer_by_name  # noqa: E402
from pygments.util import ClassNotFound  # noqa: E402

APP_ID = "io.github.mdview.MdView"
APP_NAME = "MD View"
VERSION = "1.0"
MD_EXTS = (".md", ".markdown", ".mdown", ".mkd", ".mkdn", ".mdwn", ".mdtext", ".txt")

# --------------------------------------------------------------------------
# Markdown rendering
# --------------------------------------------------------------------------

_formatter = HtmlFormatter(nowrap=True)


def _highlight(code, lang, _attrs):
    if not lang:
        return ""
    try:
        lexer = get_lexer_by_name(lang.strip().split()[0], stripall=False)
    except ClassNotFound:
        return ""
    return pyg_highlight(code, lexer, _formatter)


_md = MarkdownIt("gfm-like", {"highlight": _highlight, "typographer": False})

FRONT_MATTER_RE = re.compile(r"\A(?:﻿)?---[ \t]*\r?\n.*?\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|\Z)", re.S)
TASK_RE = re.compile(r"^\[([ xX])\][ \t]+")


def _slugify(text):
    text = unicodedata.normalize("NFKC", text).strip().lower()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.U)
    return re.sub(r"\s+", "-", text) or "section"


def _post_process(tokens):
    """Add heading ids (collecting a TOC) and render GFM task lists."""
    toc, seen = [], {}
    for i, tok in enumerate(tokens):
        if tok.type == "heading_open" and i + 1 < len(tokens):
            inline = tokens[i + 1]
            title = "".join(
                c.content for c in (inline.children or []) if c.type in ("text", "code_inline")
            ) or inline.content
            slug = _slugify(title)
            n = seen.get(slug, 0)
            seen[slug] = n + 1
            if n:
                slug = f"{slug}-{n}"
            tok.attrSet("id", slug)
            toc.append((int(tok.tag[1]), title, slug))
        elif tok.type == "list_item_open":
            # list_item_open, paragraph_open, inline
            if i + 2 < len(tokens) and tokens[i + 1].type == "paragraph_open":
                inline = tokens[i + 2]
                kids = inline.children or []
                if inline.type == "inline" and kids and kids[0].type == "text":
                    m = TASK_RE.match(kids[0].content)
                    if m:
                        checked = " checked" if m.group(1) in "xX" else ""
                        kids[0].content = kids[0].content[m.end():]
                        box = Token("html_inline", "", 0)
                        box.content = f'<input type="checkbox" disabled{checked}> '
                        kids.insert(0, box)
                        tok.attrJoin("class", "task-list-item")
    return toc


def render_markdown(text):
    text = FRONT_MATTER_RE.sub("", text, count=1)
    env = {}
    tokens = _md.parse(text, env)
    toc = _post_process(tokens)
    body = _md.renderer.render(tokens, _md.options, env)
    return body, toc


def _pyg_css(style, scope):
    css = HtmlFormatter(style=style).get_style_defs(f"html.{scope} pre")
    # Keep only token rules; we style <pre> background ourselves.
    return "\n".join(l for l in css.splitlines() if not re.match(rf"^html\.{scope} pre \{{", l))


PAGE_CSS = """
:root { color-scheme: light; }
html.dark { color-scheme: dark; }
html {
  --fg: #1f2328; --muted: #59636e; --bg: #ffffff; --border: #d1d9e0;
  --code-bg: #f6f8fa; --link: #0969da; --quote: #59636e; --mark: #fff8c5;
  --row: #f6f8fa;
}
html.dark {
  --fg: #e6e6e6; --muted: #9198a1; --bg: #1e1e1e; --border: #3d444d;
  --code-bg: #2a2a2a; --link: #6cb6ff; --quote: #9198a1; --mark: #5c4d00;
  --row: #252525;
}
html, body { background: var(--bg); color: var(--fg); }
body {
  font-family: "Cantarell", "Ubuntu", "Noto Sans", "DejaVu Sans", sans-serif;
  font-size: 16px; line-height: 1.6; margin: 0;
  word-wrap: break-word;
}
main { max-width: 860px; margin: 0 auto; padding: 32px 40px 80px; }
h1, h2, h3, h4, h5, h6 { margin: 1.5em 0 0.6em; line-height: 1.25; font-weight: 600; scroll-margin-top: 16px; }
h1 { font-size: 2em; padding-bottom: .3em; border-bottom: 1px solid var(--border); }
h2 { font-size: 1.5em; padding-bottom: .3em; border-bottom: 1px solid var(--border); }
h3 { font-size: 1.25em; } h4 { font-size: 1em; } h5 { font-size: .875em; }
h6 { font-size: .85em; color: var(--muted); }
main > :first-child { margin-top: 0; }
p, ul, ol, blockquote, pre, table, dl { margin: 0 0 1em; }
a { color: var(--link); text-decoration: none; }
a:hover { text-decoration: underline; }
img { max-width: 100%; height: auto; }
hr { height: 2px; border: 0; background: var(--border); margin: 1.5em 0; }
blockquote { padding: 0 1em; color: var(--quote); border-left: .25em solid var(--border); }
ul, ol { padding-left: 2em; }
li + li { margin-top: .25em; }
li.task-list-item { list-style: none; }
li.task-list-item input { accent-color: var(--link); margin: 0 .35em 0 -1.4em; vertical-align: middle; }
code, pre, kbd, samp {
  font-family: "Ubuntu Mono", "DejaVu Sans Mono", "Noto Sans Mono", monospace; font-size: 0.9em;
}
:not(pre) > code {
  background: var(--code-bg); padding: .15em .4em; border-radius: 6px;
}
pre {
  background: var(--code-bg); padding: 14px 16px; border-radius: 8px;
  overflow: auto; line-height: 1.45;
}
pre code { background: none; padding: 0; font-size: 0.9em; }
kbd {
  border: 1px solid var(--border); border-bottom-width: 2px; border-radius: 4px;
  padding: .1em .4em; background: var(--code-bg);
}
mark { background: var(--mark); color: inherit; }
table { border-collapse: collapse; display: block; overflow: auto; max-width: 100%; }
th, td { border: 1px solid var(--border); padding: 6px 13px; }
th { font-weight: 600; }
tr:nth-child(2n) td { background: var(--row); }
details { margin: 0 0 1em; }
summary { cursor: pointer; }
"""

PAGE_CSS += _pyg_css("default", "light") + "\n" + _pyg_css("github-dark", "dark")


def build_page(body, dark, title):
    cls = "dark" if dark else "light"
    return (
        f'<!DOCTYPE html><html class="{cls}"><head><meta charset="utf-8">'
        f"<title>{html.escape(title)}</title><style>{PAGE_CSS}</style></head>"
        f"<body><main>{body}</main></body></html>"
    )


# --------------------------------------------------------------------------
# UI
# --------------------------------------------------------------------------


def is_markdown_path(path):
    return path.lower().endswith(MD_EXTS)


class ViewerWindow(Adw.ApplicationWindow):
    def __init__(self, app, screenshot=None):
        super().__init__(application=app, title=APP_NAME)
        self.set_default_size(1000, 760)
        self.file = None
        self.text = ""
        self.toc = []
        self.monitor = None
        self.reload_source = 0
        self.restore_y = None
        self.screenshot = screenshot

        # --- WebView ---------------------------------------------------
        self.webview = WebKit.WebView()
        s = self.webview.get_settings()
        s.set_enable_javascript(True)            # needed for evaluate_javascript
        s.set_enable_javascript_markup(False)    # no <script> from the document
        s.set_allow_file_access_from_file_urls(True)
        s.set_enable_developer_extras(False)
        self.webview.set_vexpand(True)
        self.webview.connect("decide-policy", self.on_decide_policy)
        self.webview.connect("load-changed", self.on_load_changed)
        self.webview.connect("context-menu", lambda *a: False)

        # --- Empty state -----------------------------------------------
        open_btn = Gtk.Button(label="Open File…", halign=Gtk.Align.CENTER)
        open_btn.add_css_class("pill")
        open_btn.add_css_class("suggested-action")
        open_btn.set_action_name("win.open")
        self.status = Adw.StatusPage(
            icon_name="text-x-generic-symbolic",
            title="Open a Markdown File",
            description="Use the button below, press Ctrl+O, or drop a .md file here",
            child=open_btn,
        )

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(self.status, "empty")
        self.stack.add_named(self.webview, "doc")

        # --- Find bar --------------------------------------------------
        self.search_entry = Gtk.SearchEntry(hexpand=True, placeholder_text="Find in document")
        self.search_entry.connect("search-changed", self.on_search_changed)
        self.search_entry.connect("activate", lambda *_: self.find.search_next())
        self.search_entry.connect("next-match", lambda *_: self.find.search_next())
        self.search_entry.connect("previous-match", lambda *_: self.find.search_previous())
        self.search_entry.connect("stop-search", lambda *_: self.search_bar.set_search_mode(False))
        prev_b = Gtk.Button(icon_name="go-up-symbolic", tooltip_text="Previous (Shift+Enter)")
        prev_b.connect("clicked", lambda *_: self.find.search_previous())
        next_b = Gtk.Button(icon_name="go-down-symbolic", tooltip_text="Next (Enter)")
        next_b.connect("clicked", lambda *_: self.find.search_next())
        self.match_label = Gtk.Label(css_classes=["dim-label"])
        sbox = Gtk.Box(spacing=6)
        for w in (self.search_entry, self.match_label, prev_b, next_b):
            sbox.append(w)
        clamp = Adw.Clamp(maximum_size=600, child=sbox)
        self.search_bar = Gtk.SearchBar(child=clamp, show_close_button=True)
        self.search_bar.connect_entry(self.search_entry)
        self.search_bar.connect("notify::search-mode-enabled", self.on_search_mode)
        self.find = self.webview.get_find_controller()
        self.find.connect("counted-matches", self.on_counted)
        self.find.connect("failed-to-find-text", lambda *_: self.match_label.set_text("No matches"))

        # --- Table of contents sidebar ---------------------------------
        self.toc_list = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.toc_list.connect("row-activated", self.on_toc_activated)
        toc_scroll = Gtk.ScrolledWindow(child=self.toc_list, vexpand=True,
                                        hscrollbar_policy=Gtk.PolicyType.NEVER)
        toc_header = Adw.HeaderBar(show_title=False)
        toc_header.set_title_widget(Gtk.Label(label="Contents", css_classes=["heading"]))
        toc_view = Adw.ToolbarView(content=toc_scroll)
        toc_view.add_top_bar(toc_header)

        # --- Header bar ------------------------------------------------
        self.win_title = Adw.WindowTitle(title=APP_NAME)
        header = Adw.HeaderBar(title_widget=self.win_title)
        self.toc_btn = Gtk.ToggleButton(icon_name="sidebar-show-symbolic",
                                        tooltip_text="Table of Contents (F9)")
        header.pack_start(self.toc_btn)
        ob = Gtk.Button(icon_name="document-open-symbolic", tooltip_text="Open (Ctrl+O)")
        ob.set_action_name("win.open")
        header.pack_start(ob)

        menu = Gio.Menu()
        sec1 = Gio.Menu()
        sec1.append("New Window", "app.new-window")
        sec1.append("Reload", "win.reload")
        sec1.append("Find…", "win.find")
        sec1.append("Print…", "win.print")
        menu.append_section(None, sec1)
        sec2 = Gio.Menu()
        sec2.append("Zoom In", "win.zoom-in")
        sec2.append("Zoom Out", "win.zoom-out")
        sec2.append("Reset Zoom", "win.zoom-reset")
        menu.append_section(None, sec2)
        sec3 = Gio.Menu()
        sec3.append("Open in Text Editor", "win.edit")
        sec3.append("Keyboard Shortcuts", "app.shortcuts")
        sec3.append(f"About {APP_NAME}", "app.about")
        menu.append_section(None, sec3)
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu,
                                       primary=True, tooltip_text="Main Menu"))

        content_view = Adw.ToolbarView(content=self.stack)
        content_view.add_top_bar(header)
        content_view.add_top_bar(self.search_bar)

        self.split = Adw.OverlaySplitView(sidebar=toc_view, content=content_view,
                                          show_sidebar=False, min_sidebar_width=220,
                                          max_sidebar_width=320)
        self.toc_btn.bind_property("active", self.split, "show-sidebar",
                                   gi.repository.GObject.BindingFlags.BIDIRECTIONAL)

        self.toast = Adw.ToastOverlay(child=self.split)
        self.set_content(self.toast)

        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 640sp"))
        bp.add_setter(self.split, "collapsed", True)
        self.add_breakpoint(bp)

        # --- Drag & drop ------------------------------------------------
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", self.on_drop)
        self.add_controller(drop)

        # --- Actions ----------------------------------------------------
        self._add_action("open", self.on_open, ["<Control>o"])
        self._add_action("reload", lambda *_: self.reload(), ["<Control>r", "F5"])
        self._add_action("find", self.on_find, ["<Control>f"])
        self._add_action("print", self.on_print, ["<Control>p"])
        self._add_action("zoom-in", lambda *_: self.zoom(0.1), ["<Control>plus", "<Control>equal", "<Control>KP_Add"])
        self._add_action("zoom-out", lambda *_: self.zoom(-0.1), ["<Control>minus", "<Control>KP_Subtract"])
        self._add_action("zoom-reset", lambda *_: self.webview.set_zoom_level(1.0), ["<Control>0"])
        self._add_action("toc", lambda *_: self.toc_btn.set_active(not self.toc_btn.get_active()), ["F9"])
        self._add_action("edit", self.on_edit, ["<Control>e"])
        self._add_action("close", lambda *_: self.close(), ["<Control>w"])
        self.update_actions()

        self.style = Adw.StyleManager.get_default()
        self.style.connect("notify::dark", lambda *_: self.render(keep_scroll=True))

    # ------------------------------------------------------------------ util
    def _add_action(self, name, cb, accels=None):
        act = Gio.SimpleAction.new(name, None)
        act.connect("activate", cb)
        self.add_action(act)
        if accels:
            self.get_application().set_accels_for_action(f"win.{name}", accels)

    def update_actions(self):
        has = self.file is not None
        for n in ("reload", "find", "print", "zoom-in", "zoom-out", "zoom-reset", "edit"):
            self.lookup_action(n).set_enabled(has)
        self.toc_btn.set_sensitive(has and bool(self.toc))

    def notify(self, msg):
        self.toast.add_toast(Adw.Toast(title=msg, timeout=3))

    # ---------------------------------------------------------- open / load
    def on_open(self, *_):
        dlg = Gtk.FileDialog(title="Open Markdown File")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        f_md = Gtk.FileFilter(name="Markdown")
        f_md.add_mime_type("text/markdown")
        for e in MD_EXTS:
            f_md.add_suffix(e.lstrip("."))
        f_all = Gtk.FileFilter(name="All Files")
        f_all.add_pattern("*")
        filters.append(f_md)
        filters.append(f_all)
        dlg.set_filters(filters)
        dlg.set_default_filter(f_md)
        if self.file and self.file.get_parent():
            dlg.set_initial_folder(self.file.get_parent())

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            self.get_application().open_in_window(f, self)

        dlg.open(self, None, done)

    def on_drop(self, _target, value, _x, _y):
        files = value.get_files()
        if not files:
            return False
        app = self.get_application()
        app.open_in_window(files[0], self)
        for f in files[1:]:
            app.open_in_window(f, None)
        return True

    def load_file(self, gfile):
        path = gfile.get_path()
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError as e:
            self.notify(f"Cannot open file: {e.strerror}")
            return False
        self.text = data.decode("utf-8", errors="replace")
        same = self.file is not None and self.file.equal(gfile)
        self.file = gfile
        if not same:
            self._watch()
        name = gfile.get_basename()
        parent = os.path.dirname(path).replace(os.path.expanduser("~"), "~", 1)
        self.win_title.set_title(name)
        self.win_title.set_subtitle(parent)
        self.set_title(f"{name} — {APP_NAME}")
        self.get_application().recent_add(gfile)
        self.render(keep_scroll=same)
        return True

    def render(self, keep_scroll=False):
        if self.file is None:
            return
        body, self.toc = render_markdown(self.text)
        page = build_page(body, self.style.get_dark(), self.file.get_basename())
        self._fill_toc()
        self.update_actions()

        def do_load():
            self.webview.load_html(page, self.file.get_uri())
            self.stack.set_visible_child_name("doc")

        if keep_scroll and self.stack.get_visible_child_name() == "doc":
            def got(wv, res):
                try:
                    self.restore_y = wv.evaluate_javascript_finish(res).to_double()
                except GLib.Error:
                    self.restore_y = None
                do_load()
            self.webview.evaluate_javascript("window.scrollY", -1, None, None, None, got)
        else:
            self.restore_y = None
            do_load()

    def reload(self):
        if self.file:
            self.load_file(self.file)

    def on_load_changed(self, wv, event):
        if event != WebKit.LoadEvent.FINISHED:
            return
        if self.restore_y:
            wv.evaluate_javascript(f"window.scrollTo(0, {int(self.restore_y)})", -1, None, None, None, None)
            self.restore_y = None
        if self.screenshot:
            GLib.timeout_add(300, self._take_screenshot)

    def _take_screenshot(self):
        path, self.screenshot = self.screenshot, None

        def done(wv, res):
            try:
                tex = wv.get_snapshot_finish(res)
                tex.save_to_png(path)
                print(f"saved {path}")
            except GLib.Error as e:
                print(f"snapshot failed: {e.message}", file=sys.stderr)
            self.get_application().quit()

        self.webview.get_snapshot(WebKit.SnapshotRegion.FULL_DOCUMENT,
                                  WebKit.SnapshotOptions.NONE, None, done)
        return False

    # ------------------------------------------------------------ live reload
    def _watch(self):
        if self.monitor:
            self.monitor.cancel()
        parent = self.file.get_parent()
        try:
            self.monitor = parent.monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        except GLib.Error:
            self.monitor = None
            return
        self.monitor.connect("changed", self.on_dir_changed)

    def on_dir_changed(self, _mon, f, other, event):
        if self.file is None:
            return
        name = self.file.get_basename()
        names = {f.get_basename() if f else None, other.get_basename() if other else None}
        if name not in names:
            return
        if event in (Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.CREATED,
                     Gio.FileMonitorEvent.MOVED_IN, Gio.FileMonitorEvent.RENAMED,
                     Gio.FileMonitorEvent.CHANGED):
            if self.reload_source:
                GLib.source_remove(self.reload_source)
            self.reload_source = GLib.timeout_add(200, self._debounced_reload)

    def _debounced_reload(self):
        self.reload_source = 0
        if self.file and self.file.query_exists(None):
            self.load_file(self.file)
        return False

    # ------------------------------------------------------------ navigation
    def on_decide_policy(self, wv, decision, dtype):
        if dtype not in (WebKit.PolicyDecisionType.NAVIGATION_ACTION,
                         WebKit.PolicyDecisionType.NEW_WINDOW_ACTION):
            return False
        uri = decision.get_navigation_action().get_request().get_uri()
        current = self.file.get_uri() if self.file else None
        base = uri.split("#", 1)[0]

        # The document itself and in-page anchors.
        if current and base == current:
            if dtype == WebKit.PolicyDecisionType.NAVIGATION_ACTION:
                decision.use()
            else:
                decision.ignore()
                frag = uri.split("#", 1)[1] if "#" in uri else ""
                self.scroll_to(GLib.Uri.unescape_string(frag) or frag)
            return True
        if uri.startswith("about:") or uri.startswith("data:"):
            decision.use()
            return True

        decision.ignore()
        scheme = GLib.Uri.peek_scheme(uri) or ""
        if scheme == "file":
            gf = Gio.File.new_for_uri(base)
            path = gf.get_path() or ""
            if is_markdown_path(path) and os.path.isfile(path):
                self.get_application().open_in_window(gf, self)
            elif os.path.exists(path):
                Gtk.FileLauncher.new(gf).launch(self, None, None, None)
            else:
                self.notify("Linked file not found")
        elif scheme:
            Gtk.UriLauncher.new(uri).launch(self, None, None, None)
        return True

    def scroll_to(self, anchor):
        js = ("(function(a){var e=document.getElementById(a)||document.getElementsByName(a)[0];"
              "if(e)e.scrollIntoView({behavior:'smooth'});})(%s)" % GLib.strescape(anchor).join('""'))
        self.webview.evaluate_javascript(js, -1, None, None, None, None)

    # -------------------------------------------------------------- TOC
    def _fill_toc(self):
        while (row := self.toc_list.get_row_at_index(0)) is not None:
            self.toc_list.remove(row)
        if not self.toc:
            self.toc_btn.set_active(False)
            return
        top = min(level for level, _, _ in self.toc)
        for level, title, slug in self.toc:
            lbl = Gtk.Label(label=title, xalign=0, ellipsize=3, tooltip_text=title,
                            margin_start=12 * (level - top))
            if level == top:
                lbl.add_css_class("heading")
            row = Gtk.ListBoxRow(child=lbl)
            row.slug = slug
            self.toc_list.append(row)

    def on_toc_activated(self, _lb, row):
        self.scroll_to(row.slug)
        if self.split.get_collapsed():
            self.split.set_show_sidebar(False)

    # -------------------------------------------------------------- find
    def on_find(self, *_):
        self.search_bar.set_search_mode(True)
        self.search_entry.grab_focus()

    def on_search_mode(self, bar, _p):
        if not bar.get_search_mode():
            self.find.search_finish()
            self.match_label.set_text("")
            self.webview.grab_focus()

    def on_search_changed(self, entry):
        text = entry.get_text()
        if not text:
            self.find.search_finish()
            self.match_label.set_text("")
            return
        opts = WebKit.FindOptions.CASE_INSENSITIVE | WebKit.FindOptions.WRAP_AROUND
        self.find.count_matches(text, opts, 1000)
        self.find.search(text, opts, 1000)

    def on_counted(self, _fc, n):
        self.match_label.set_text(f"{n} match" + ("" if n == 1 else "es"))

    # -------------------------------------------------------------- misc
    def zoom(self, delta):
        z = min(3.0, max(0.3, self.webview.get_zoom_level() + delta))
        self.webview.set_zoom_level(z)

    def on_print(self, *_):
        WebKit.PrintOperation.new(self.webview).run_dialog(self)

    def on_edit(self, *_):
        if self.file:
            Gtk.FileLauncher.new(self.file).launch(self, None, None, None)


class ViewerApp(Adw.Application):
    def __init__(self, screenshot=None, force_dark=None):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_OPEN | Gio.ApplicationFlags.NON_UNIQUE
                         if screenshot else Gio.ApplicationFlags.HANDLES_OPEN)
        self.screenshot = screenshot
        self.force_dark = force_dark
        self.recent = Gtk.RecentManager.get_default()

        for name, cb, accels in (
            ("new-window", lambda *_: self.new_window().present(), ["<Control>n"]),
            ("about", self.on_about, None),
            ("shortcuts", self.on_shortcuts, ["<Control>question"]),
            ("quit", lambda *_: self.quit(), ["<Control>q"]),
        ):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", cb)
            self.add_action(act)
            if accels:
                self.set_accels_for_action(f"app.{name}", accels)

    def do_startup(self):
        Adw.Application.do_startup(self)
        if self.force_dark is not None:
            Adw.StyleManager.get_default().set_color_scheme(
                Adw.ColorScheme.FORCE_DARK if self.force_dark else Adw.ColorScheme.FORCE_LIGHT)

    def new_window(self):
        return ViewerWindow(self, screenshot=self.screenshot)

    def do_activate(self):
        win = self.get_active_window() or self.new_window()
        win.present()

    def do_open(self, files, _n, _hint):
        for f in files:
            self.open_in_window(f, None)

    def open_in_window(self, gfile, preferred):
        # Re-use a window already showing this file.
        for w in self.get_windows():
            if isinstance(w, ViewerWindow) and w.file and w.file.equal(gfile):
                w.present()
                return
        win = preferred
        if win is None or win.file is not None:
            empty = [w for w in self.get_windows() if isinstance(w, ViewerWindow) and w.file is None]
            win = empty[0] if empty else self.new_window()
        if not os.path.isfile(gfile.get_path() or ""):
            win.present()
            win.notify(f"Not a file: {gfile.get_parse_name()}")
            return
        win.load_file(gfile)
        win.present()

    def recent_add(self, gfile):
        try:
            self.recent.add_item(gfile.get_uri())
        except Exception:
            pass

    def on_about(self, *_):
        about = Adw.AboutDialog(
            application_name=APP_NAME, application_icon="text-x-generic",
            version=VERSION, comments="A simple, fast Markdown viewer",
            license_type=Gtk.License.MIT_X11,
        )
        about.present(self.get_active_window())

    def on_shortcuts(self, *_):
        rows = [
            ("Open file", "Ctrl+O"), ("New window", "Ctrl+N"), ("Reload", "Ctrl+R / F5"),
            ("Find", "Ctrl+F"), ("Table of contents", "F9"), ("Print", "Ctrl+P"),
            ("Zoom in / out / reset", "Ctrl++ / Ctrl+- / Ctrl+0"),
            ("Open in text editor", "Ctrl+E"), ("Close window", "Ctrl+W"), ("Quit", "Ctrl+Q"),
        ]
        group = Adw.PreferencesGroup()
        for title, keys in rows:
            r = Adw.ActionRow(title=title)
            r.add_suffix(Gtk.Label(label=keys, css_classes=["dim-label"]))
            group.add(r)
        page = Adw.PreferencesPage()
        page.add(group)
        dlg = Adw.Dialog(title="Keyboard Shortcuts", content_width=420, content_height=560)
        tv = Adw.ToolbarView(content=page)
        tv.add_top_bar(Adw.HeaderBar())
        dlg.set_child(tv)
        dlg.present(self.get_active_window())


def main(argv):
    screenshot, force_dark, rest = None, None, [argv[0]]
    it = iter(argv[1:])
    for a in it:
        if a == "--screenshot":
            screenshot = os.path.abspath(next(it))
        elif a == "--dark":
            force_dark = True
        elif a == "--light":
            force_dark = False
        else:
            rest.append(a)
    app = ViewerApp(screenshot=screenshot, force_dark=force_dark)
    return app.run(rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
