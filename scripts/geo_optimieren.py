#!/usr/bin/env python3
"""
GEO – Optimierung für KI-Suchen (Gemini, ChatGPT, Perplexity, Claude …) – 12.12.2026
=====================================================================================
Läuft automatisch nach jedem Push (.github/workflows/geo.yml). Macht zwei Dinge:

1. Jede indexierbare Seite bekommt einen Steckbrief für Maschinen (JSON-LD, Block mit data-geo="familie"):
   Website, die Autoren mit ihrer Erfahrung (wie auf der Seite „Über uns“) und die Seite selbst als Erfahrungsartikel mit
   Überschrift, Beschreibung, Bild und Datum der letzten echten Änderung (Bot-Commits zählen nicht). Seiten, deren Überschrift
   eine Frage ist, werden zusätzlich als Frage mit Antwort markiert. Vorhandene Angaben bleiben unverändert;
   der Block wird bei jedem Lauf ersetzt, nie doppelt eingefügt. Weiterleitungen und noindex-Seiten bleiben unberührt.
2. llms.txt wird neu gebaut: Kopf aus scripts/llms_kopf.md (von Hand) + automatisch alle Seiten mit Beschreibung.
Einstellungen für die jeweilige Website stehen in KONFIG weiter unten.
"""
from __future__ import annotations

import html
import json
import os
import re
import subprocess
from datetime import date
from pathlib import Path
from urllib.parse import quote

REPO = Path(__file__).resolve().parents[1]
KONFIG = json.loads((REPO / "scripts" / "geo_konfig.json").read_text(encoding="utf-8"))
BASE = KONFIG["adresse"]
SITE_ID = BASE + "/#website"
AUS_ORDNER = {".git", ".github", "includes", "preview", "node_modules", "scripts", "bilder", "css", "js", "_etsy"}
AUS_NAMEN = {"404.html", "sitemap.html", "cookie-banner.html", "sticky-button.html"}
BOTS = {"github actions", "github-actions", "github-actions[bot]"}
NOINDEX = re.compile(r'<meta\s+name=["\']robots["\']\s+content=["\'][^"\']*noindex', re.I)
WEITERLEITUNG = re.compile(r'<meta\s+http-equiv=["\']refresh', re.I)
GEO_RE = re.compile(r'\s*<script type="application/ld\+json" data-geo="familie">.*?</script>', re.S)

AUTOREN = [{"@type": "Person", "@id": BASE + "/#" + a["id"], "name": a["name"], "jobTitle": a["beruf"], "url": BASE + KONFIG["ueber_uns"],
            "knowsAbout": KONFIG["themen"]} for a in KONFIG["autoren"]]
AUTOR_REFS = [{"@id": a["@id"]} for a in AUTOREN]
WEBSITE = {"@type": "WebSite", "@id": SITE_ID, "name": KONFIG["name"], "url": BASE + "/", "inLanguage": KONFIG["sprache"],
           "description": KONFIG["beschreibung"], "author": AUTOR_REFS, "publisher": AUTOR_REFS}


def git_daten() -> dict:
    try:
        out = subprocess.run(["git", "-c", "core.quotepath=off", "log", "--format=@@%an|%cs", "--name-only"], cwd=REPO,
                             capture_output=True, text=True, check=True, encoding="utf-8").stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return {}
    mensch, egal, autor, tag = {}, {}, "", ""
    for z in out.splitlines():
        if z.startswith("@@"):
            autor, tag = z[2:].rsplit("|", 1)
            continue
        z = z.strip()
        if z:
            egal.setdefault(z, tag)
            if autor.strip().lower() not in BOTS:
                mensch.setdefault(z, tag)
    return {p: mensch.get(p) or egal[p] for p in egal}


def seiten() -> list[str]:
    raus = []
    for root, dirs, files in os.walk(REPO):
        dirs[:] = sorted(d for d in dirs if d not in AUS_ORDNER)
        for fn in sorted(files):
            if not fn.endswith(".html") or fn in AUS_NAMEN or fn.lower().startswith(("google", "pinterest")):
                continue
            rel = Path(root, fn).relative_to(REPO).as_posix()
            kopf = Path(root, fn).read_text(encoding="utf-8", errors="ignore")[:20000]
            if NOINDEX.search(kopf) or WEITERLEITUNG.search(kopf) or "</head>" not in kopf.lower():
                continue
            raus.append(rel)
    return raus


def url(rel: str) -> str:
    if rel == "index.html":
        return BASE + "/"
    if rel.endswith("/index.html"):
        return f"{BASE}/{quote(rel[:-len('index.html')], safe='/:.-_~')}"
    return f"{BASE}/{quote(rel, safe='/:.-_~')}"


def text(x: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()


def meta(s: str, name: str, attr="name") -> str:
    m = re.search(rf'<meta\s+{attr}=["\']{re.escape(name)}["\']\s+content=["\']([^"\']*)["\']', s, re.I) or \
        re.search(rf'<meta\s+content=["\']([^"\']*)["\']\s+{attr}=["\']{re.escape(name)}["\']', s, re.I)
    return html.unescape(m.group(1)).strip() if m else ""


def titel(s: str) -> str:
    m = re.search(r"<title>(.*?)</title>", s, re.S | re.I)
    return text(m.group(1)) if m else ""


def ueberschrift(s: str) -> tuple[str, int]:
    m = re.search(r"<h1[^>]*>(.*?)</h1>", s, re.S | re.I)
    return (text(m.group(1)), m.end()) if m else ("", 0)


def antwort(s: str, ab: int) -> str:
    teile, n = [], 0
    for p in re.findall(r"<p[^>]*>(.*?)</p>", s[ab:ab + 20000], re.S | re.I):
        p = text(p)
        if len(p) < 40:
            continue
        teile.append(p)
        n += len(p)
        if n > 600 or len(teile) >= 3:
            break
    return " ".join(teile)


def knoten(rel: str, s: str, datum: str | None) -> dict:
    u = url(rel)
    h1, ende = ueberschrift(s)
    besch = meta(s, "description") or meta(s, "og:description", "property")
    rechtlich = any(k in rel for k in ("impressum", "datenschutz", "agb", "cookies", "privacy", "terms", "disclaimer", "transparen", "rechtliches"))
    seite = {"@type": "WebPage", "@id": u + "#seite", "url": u, "name": titel(s), "inLanguage": KONFIG["sprache"],
             "isPartOf": {"@id": SITE_ID}, "publisher": AUTOR_REFS}
    if besch:
        seite["description"] = besch
    if datum:
        seite["dateModified"] = datum
    bild = meta(s, "og:image", "property")
    graph = [WEBSITE, *AUTOREN, seite]
    if rel != "index.html" and not rechtlich and h1 and rel.count("/") >= 1:      # Ratgeber-Seiten in Unterordnern = Erfahrungsartikel
        artikel = {"@type": "Article", "@id": u + "#artikel", "headline": h1[:110], "url": u, "inLanguage": KONFIG["sprache"],
                   "author": AUTOR_REFS, "publisher": AUTOR_REFS, "isPartOf": {"@id": SITE_ID}, "mainEntityOfPage": {"@id": u + "#seite"},
                   "about": KONFIG["themen"][:3], "audience": {"@type": "PeopleAudience", "audienceType": KONFIG["zielgruppe"]}}
        if besch:
            artikel["description"] = besch
        if datum:
            artikel["dateModified"] = datum
        if bild:
            artikel["image"] = bild if bild.startswith("http") else BASE + "/" + bild.lstrip("/")
        graph.append(artikel)
        if h1.rstrip().endswith("?"):
            a = antwort(s, ende)
            if a:
                graph.append({"@type": "FAQPage", "@id": u + "#frage", "url": u, "inLanguage": KONFIG["sprache"],
                              "mainEntity": [{"@type": "Question", "name": h1, "acceptedAnswer": {"@type": "Answer", "text": a}}]})
    return {"@context": "https://schema.org", "@graph": graph}


def einfuegen(s: str, block: str) -> str:
    s = GEO_RE.sub("", s)
    i = s.lower().find("</head>")
    return s if i < 0 else s[:i].rstrip() + "\n" + block + "\n" + s[i:]


def llms_bauen(liste):
    kopf_f = REPO / "scripts" / "llms_kopf.md"
    kopf = kopf_f.read_text(encoding="utf-8").rstrip() if kopf_f.exists() else "# " + KONFIG["name"]
    gruppen: dict[str, list] = {}
    for rel, t, d in liste:
        if rel == "index.html" or any(k in rel for k in ("impressum", "datenschutz", "agb", "cookies", "privacy", "terms", "rechtliches")):
            continue
        ordner = rel.split("/")[0] if "/" in rel else ""
        g = KONFIG["gruppen"].get(ordner, KONFIG["gruppen"][""])
        name = re.sub(r"\s*[|–-]\s*[^|–-]*$", "", t) if " | " in t else t
        gruppen.setdefault(g, []).append(f"- [{name or rel}]({url(rel)})" + (f": {d}" if d else ""))
    teile = [kopf, "", f"## {KONFIG['alle_seiten']} ({date.today().isoformat()})", ""]
    for g in dict.fromkeys(KONFIG["gruppen"].values()):
        if gruppen.get(g):
            teile += [f"### {g}", "", *sorted(gruppen[g], key=str.lower), ""]
    (REPO / "llms.txt").write_text("\n".join(teile).rstrip() + "\n", encoding="utf-8")
    print(f"llms.txt: {sum(len(z) for z in gruppen.values())} Seiten")


def main():
    daten = git_daten()
    geaendert, liste = 0, []
    for rel in seiten():
        f = REPO / rel
        s = f.read_text(encoding="utf-8", errors="ignore")
        block = ('<script type="application/ld+json" data-geo="familie">'
                 + json.dumps(knoten(rel, s, daten.get(rel)), ensure_ascii=False).replace("</", "<\\/") + "</script>")
        neu = einfuegen(s, block)
        if neu != s:
            f.write_text(neu, encoding="utf-8")
            geaendert += 1
        liste.append((rel, titel(s), meta(s, "description")))
    llms_bauen(liste)
    print(f"GEO-Steckbrief: {geaendert} Seiten aktualisiert, {len(liste)} Seiten geprüft")


if __name__ == "__main__":
    main()
