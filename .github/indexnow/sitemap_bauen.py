"""Sitemap bauen (28.11.2026, Reichweite): schreibt sitemap.xml aus allen Seiten, die Google & Co. sehen sollen.
Läuft als GitHub Action (.github/workflows/sitemap-bauen.yml) nach jedem Hochladen. Nichts von Hand nötig.

Aufgenommen: jede .html-Seite mit canonical auf diese Domain (sonst Dateipfad), ohne noindex, ohne 404.html,
ohne Ordner mit _ oder . am Anfang. lastmod = Datum der letzten Änderung laut Git. Startseite Priorität 1.0.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
from indexnow import adresse          # noqa: E402  gleiche Regeln wie beim Melden


def datum(pfad: str) -> str:
    try:
        d = subprocess.run(["git", "log", "-1", "--format=%cs", "--", pfad], capture_output=True, text=True).stdout.strip()
    except Exception:                  # noqa: BLE001
        d = ""
    return d


def main(a: list[str]) -> int:
    host = a[a.index("--host") + 1].lower()
    eintraege: dict[str, str] = {}
    for f in sorted(Path(".").rglob("*.html")):
        pfad = f.as_posix()
        u = adresse(f, pfad, host)
        if u and u not in eintraege:
            eintraege[u] = datum(pfad)
    zeilen = []
    for u in sorted(eintraege, key=lambda x: (x != f"https://{host}/", x)):
        prio = "1.0" if u == f"https://{host}/" else "0.6"
        lm = f"<lastmod>{eintraege[u]}</lastmod>" if eintraege[u] else ""
        zeilen.append(f"  <url><loc>{escape(u)}</loc>{lm}<priority>{prio}</priority></url>")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           + "\n".join(zeilen) + "\n</urlset>\n")
    alt = Path("sitemap.xml").read_text(encoding="utf-8") if Path("sitemap.xml").is_file() else ""
    if alt != xml:
        Path("sitemap.xml").write_text(xml, encoding="utf-8")
        print(f"sitemap.xml neu geschrieben: {len(zeilen)} Seiten")
    else:
        print(f"sitemap.xml unverändert: {len(zeilen)} Seiten")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
