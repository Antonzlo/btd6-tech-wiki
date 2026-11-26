"""Normalize source icons for social covers using the existing ImageMagick tooling."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wiki.core import DATA, SOCIAL_DIR, SOCIAL_ICONS, icon_path
from wiki.social import PNG


def main():
    icons = {icon_path(kind, oid) for kind, oid in SOCIAL_ICONS.values()}
    for kind in ("maps", "heroes", "towers"):
        icons.update((DATA / "icons" / "web" / kind).glob("*.webp"))
    for source in sorted(icons):
        if not source.is_file():
            continue
        destination = DATA / SOCIAL_DIR / "art" / source.parent.name / source.with_suffix(".png").name
        header = source.read_bytes()[:29]
        if header.startswith(PNG) and header[24:29] == bytes((8, 6, 0, 0, 0)):
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["magick", str(source), "-strip", "PNG32:" + str(destination)], check=True)


if __name__ == "__main__":
    main()
