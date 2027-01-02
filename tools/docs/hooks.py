"""Hooks of MkDocs for the site of the documentation (see mkdocs.yml)."""

import os
import posixpath
import re
from pathlib import Path

from mkdocs.plugins import event_priority
from mkdocs.structure.files import File

# the tag, when a version is published: the links go to the files of that version
REF = os.environ.get("GITHUB_REF_NAME", "master")
CHANGELOG = "changelog.md"  # the page that has CHANGES.md
LINK = re.compile(r"(\]\()([^)\s#]+)")
PREVIEW = os.environ.get("DOCS_PREVIEW")  # of a version that is not published yet


# before the plugin privacy, that keeps the address to write where the script of the drawings is
@event_priority(100)
def on_config(config):
    if PREVIEW:
        config.site_name += " (preview)"
        config.site_url += "preview/"
    return config


def on_post_page(output, page, config):
    """The searchers must not show a preview."""
    return output.replace("<head>", '<head><meta name="robots" content="noindex">', 1) if PREVIEW else output


def on_files(files, config):
    """CHANGES.md is not in docs/: add it as a page."""
    text = Path(config.config_file_path).with_name("CHANGES.md").read_text(encoding="utf-8")
    # its first lines are a note for GitHub, the title comes later
    text = text[text.index("Changelog\n==="):]
    files.append(File.generated(config, CHANGELOG, content=text))
    return files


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
        return f"{match.group(1)}{config.repo_url.rstrip('/')}/blob/{REF}/{path}"

    return LINK.sub(replace, markdown)
