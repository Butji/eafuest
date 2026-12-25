"""Setzt die Oberfläche zusammen: externe Seite und Karten für Home Assistant."""

import json
from pathlib import Path
import re

HIER = Path(__file__).parent
ZIEL = HIER.parent / "custom_components" / "eafuest"
VERSION = json.loads((ZIEL / "manifest.json").read_text(encoding="utf-8"))["version"]


def lies(name: str) -> str:
    return (HIER / name).read_text(encoding="utf-8")


def ohne(text: str, teil: str) -> str:
    """Einen Abschnitt zwischen /*TEIL>*/ und /*<TEIL*/ weglassen."""
    return re.sub(rf"/\*{teil}>\*/.*?/\*<{teil}\*/", "", text, flags=re.DOTALL)


js, css = lies("gemeinsam.js"), lies("gemeinsam.css")
extern = ZIEL / "extern"
(extern / "seite.html").write_text(lies("seite.html"), encoding="utf-8")
(extern / "seite.css").write_text(lies("seite.css") + css, encoding="utf-8")
(extern / "seite.js").write_text(js + lies("seite.js"), encoding="utf-8")

karten = lies("karten.js").replace("/*__CSS__*/", css.replace("\\", "\\\\").replace("`", "\\`"))
ordner = HIER.parent / "karten"
ordner.mkdir(exist_ok=True)
# Zwei Dateien, damit jede unter 64 KB bleibt, der Grenze beim Einspielen als Ressource.
for datei, inhalt in {
    "eafuest-leitstelle.js": ohne(karten, "TABLET").replace("/*__GEMEINSAM__*/", ohne(js, "LISTE")),
    "eafuest-tablet.js": ohne(karten, "LEITSTELLE").replace("/*__GEMEINSAM__*/", js),
}.items():
    fertig = "\n".join(z.lstrip() for z in inhalt.replace("__VERSION__", VERSION).splitlines() if z.strip()) + "\n"
    (ordner / datei).write_text(fertig, encoding="utf-8")
    print(datei, VERSION, len(fertig.encode()), "Bytes")
