"""Setzt die Oberfläche zusammen: externe Seite und Karten für Home Assistant."""

import json
from pathlib import Path

HIER = Path(__file__).parent
ZIEL = HIER.parent / "custom_components" / "eafuest"
VERSION = json.loads((ZIEL / "manifest.json").read_text(encoding="utf-8"))["version"]


def lies(name: str) -> str:
    return (HIER / name).read_text(encoding="utf-8")


js, css = lies("gemeinsam.js"), lies("gemeinsam.css")
extern = ZIEL / "extern"
(extern / "seite.html").write_text(lies("seite.html"), encoding="utf-8")
(extern / "seite.css").write_text(lies("seite.css") + css, encoding="utf-8")
(extern / "seite.js").write_text(js + lies("seite.js"), encoding="utf-8")
karten = (
    lies("karten.js")
    .replace("/*__GEMEINSAM__*/", js)
    .replace("/*__CSS__*/", css.replace("\\", "\\\\").replace("`", "\\`"))
)
# Ohne Einrückung bleibt die Datei unter 64 KB, der Grenze beim Einspielen als Ressource.
karten = "\n".join(z.lstrip() for z in karten.splitlines() if z.strip()) + "\n"
(HIER.parent / "karten").mkdir(exist_ok=True)
(HIER.parent / "karten" / "eafuest-karten.js").write_text(
    karten.replace("__VERSION__", VERSION), encoding="utf-8"
)
print("fertig", VERSION, len(karten.encode()), "Bytes Karten")
