"""Hooks of MkDocs for the site of the documentation (see mkdocs.yml)."""

import posixpath
import re
from pathlib import Path

from mkdocs.structure.files import File

BRANCH = "master"
CHANGELOG = "changelog.md"  # the page that has CHANGES.md
LINK = re.compile(r"(\]\()([^)\s#]+)")


def on_files(files, config):
    """CHANGES.md is not in docs/: add it as a page."""
    text = Path(config.config_file_path).with_name("CHANGES.md").read_text(encoding="utf-8")
    # its first lines are a note for GitHub, the title comes later
    text = text[text.index("Changelog\n==="):]
    files.append(File.generated(config, CHANGELOG, content=text))
    return files


def on_page_context(context, page, config, nav):
    if page.file.src_uri == CHANGELOG:
        page.edit_url = f"{config.repo_url.rstrip('/')}/edit/{BRANCH}/CHANGES.md"
    return context


def on_page_markdown(markdown, page, config, files):
    """Point the links to what is not in the site to GitHub."""
    source = page.file.src_uri
    folder = "" if source == CHANGELOG else posixpath.dirname("docs/" + source)

    def replace(match):
        target = match.group(2)
        if "://" in target or target.startswith("mailto:"):
            return match.group(0)
        path = posixpath.normpath(posixpath.join(folder, target))
        if path == "CHANGES.md":
            return match.group(1) + posixpath.relpath(CHANGELOG, posixpath.dirname(source) or ".")
        page_path = path[len("docs/"):]
        if path.startswith("docs/") and not config.exclude_docs.match_file(page_path):
            return match.group(1) + page_path if source == CHANGELOG else match.group(0)
        return f"{match.group(1)}{config.repo_url.rstrip('/')}/blob/{BRANCH}/{path}"

    return LINK.sub(replace, markdown)
