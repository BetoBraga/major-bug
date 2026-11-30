"""Regenerate or verify the two static issue archives."""
import argparse
from datetime import date
from html import escape
import json
from pathlib import Path
import re


DOCS = Path(__file__).resolve().parent / "docs"
LANGUAGES = ("en", "pt-br")
DATE_FORMAT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
ARCHIVE = re.compile(r'(<ul id="archive">).*?(</ul>)', flags=re.S)


def read_archive(directory):
    language = directory.name
    manifest = json.loads((directory / "issues.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, list):
        raise ValueError(f"{language}: issues.json must contain a list")
    entries = {}
    for entry in manifest:
        if not isinstance(entry, dict):
            raise ValueError(f"{language}: expected an issue object")
        day, title = entry.get("date"), entry.get("title")
        if not isinstance(day, str) or not DATE_FORMAT.fullmatch(day):
            raise ValueError(f"{language}: invalid issue date {day!r}")
        try:
            date.fromisoformat(day)
        except ValueError:
            raise ValueError(f"{language}: invalid issue date {day!r}") from None
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"{language}: missing title for {day}")
        if day in entries:
            raise ValueError(f"{language}: duplicate date {day}")
        pdf = directory / "issues" / f"{day}.pdf"
        with pdf.open("rb") as file:
            if file.read(5) != b"%PDF-":
                raise ValueError(f"{language}: invalid PDF header in {pdf.name}")
        entries[day] = title
    extras = sorted(pdf.name for pdf in (directory / "issues").glob("*.pdf")
                    if pdf.stem not in entries)
    if extras:
        raise ValueError(f"{language}: unlisted PDF(s): {', '.join(extras)}")
    return entries


def render_archive(page, entries):
    original = page.read_text(encoding="utf-8")
    links = "\n".join(
        f'<li><a href="./issues/{day}.pdf">{day} · {escape(entries[day])}</a></li>'
        for day in sorted(entries, reverse=True)
    )
    rendered, count = ARCHIVE.subn(lambda match: f"{match[1]}\n{links}\n{match[2]}", original)
    if count != 1:
        raise ValueError(f"{page.parent.name}: archive markup missing or duplicated")
    return original, rendered


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="fail if an archive is stale, without writing files")
    args = parser.parse_args()
    try:
        archives = {language: read_archive(DOCS / language) for language in LANGUAGES}
        dates = set().union(*archives.values())
        for language, entries in archives.items():
            missing = dates - entries.keys()
            if missing:
                raise ValueError(f"edition date(s) missing from {language}: {', '.join(sorted(missing))}")

        # Validate both editions and both pages before touching either page.
        stale = []
        for language, entries in archives.items():
            page = DOCS / language / "index.html"
            original, rendered = render_archive(page, entries)
            if rendered != original:
                stale.append((page, rendered))
        if args.check and stale:
            names = ", ".join(page.parent.name for page, _ in stale)
            raise ValueError(f"stale archive ({names}); run python update_archive.py")
        for page, rendered in stale:
            page.write_text(rendered, encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
