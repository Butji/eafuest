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


js, css, hilfe = lies("gemeinsam.js"), lies("gemeinsam.css"), lies("hilfe.js")
extern = ZIEL / "extern"
(extern / "seite.html").write_text(lies("seite.html"), encoding="utf-8")
(extern / "seite.css").write_text(lies("seite.css") + css, encoding="utf-8")
for name in ("monitor.html", "monitor.css", "monitor.js", "sw.js"):
    (extern / name).write_text(lies(name), encoding="utf-8")
(extern / "seite.js").write_text(
    js + ohne(ohne(hilfe, "FAHRZEUG"), "LEITSTELLE") + lies("seite.js"), encoding="utf-8"
)

js = ohne(js, "TON")
karten = lies("karten.js").replace("/*__CSS__*/", css.replace("\\", "\\\\").replace("`", "\\`"))
ordner = HIER.parent / "karten"
ordner.mkdir(exist_ok=True)
# Mehrere Dateien, damit jede unter 64 KB bleibt, der Grenze beim Einspielen als Ressource.
for datei, inhalt in {
    "eafuest-leitstelle.js": ohne(karten, "TABLET").replace("/*__GEMEINSAM__*/", ohne(js, "LISTE")),
    "eafuest-einheiten.js": lies("einheiten.js"),
    "eafuest-anlegen.js": lies("anlegen.js"),
    "eafuest-anleitung.js": "// Anleitung der EAFüSt (FF Naila) – erstellt von Claude. Quelle: quelle/hilfe.js in Butji/eafuest\n(() => {\n"
    + ohne(ohne(ohne(hilfe, "FAHRZEUG"), "EXTERN"), "EINHEIT")
    + "window.EAF_HILFE = HILFE;\n})();\n",
    "eafuest-tablet.js": ohne(karten, "LEITSTELLE")
    .replace("/*__GEMEINSAM__*/", js)
    .replace("/*__HILFE__*/", ohne(ohne(hilfe, "EXTERN"), "LEITSTELLE")),
    # Die AAO ist ein internes Dokument der Leitstelle: aao.json bleibt lokal (.gitignore), ohne sie entfällt die Datei.
    **(
        {"eafuest-aao.js": lies("aao.js").replace("/*__AAO__*/", lies("aao.json"))}
        if (HIER / "aao.json").exists()
        else {}
    ),
}.items():
    fertig = (
        "\n".join(z.lstrip() for z in inhalt.replace("__VERSION__", VERSION).splitlines() if z.strip()) + "\n"
    )
    (ordner / datei).write_text(fertig, encoding="utf-8")
    print(datei, VERSION, len(fertig.encode()), "Bytes")
