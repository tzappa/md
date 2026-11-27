# MD View

A small native Markdown viewer for Linux (GTK4 + libadwaita + WebKitGTK).

## Features

- GitHub-flavored Markdown: tables, strikethrough, task lists, autolinks, raw HTML
- Syntax highlighting for fenced code blocks (Pygments)
- Light/dark theme that follows the system
- Table of contents sidebar (F9), find in page (Ctrl+F), zoom, print
- Live reload when the file changes on disk (scroll position is kept)
- Relative images and links work; links to other `.md` files open in the viewer,
  web links open in your browser
- YAML front matter is hidden; `<script>` in documents is never executed
- Drag & drop files onto the window

## Requirements

Ubuntu/Debian packages (already present on this machine):

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-webkit-6.0 python3-markdown-it python3-linkify-it python3-pygments
```

## Run / install

```bash
./mdview.py sample/demo.md      # run without installing
./install.sh                    # install to ~/.local (app grid + "Open With")
./install.sh --default          # ...and make it the default .md viewer
./uninstall.sh
```
