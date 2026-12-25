"""Nimmt Melder und Telefonnummern aus Texten für externe Kräfte heraus."""

from __future__ import annotations

import re

_WER = (
    r"melder(?:in)?|meldende[rn]?|mitteiler(?:in)?|anrufer(?:in)?|name(?: des melders)?|"
    r"ansprechpartner(?:in)?|kontakt|eigent(?:ü|ue)mer(?:in)?|bewohner(?:in)?|mieter(?:in)?"
)
_TEL = r"tel(?:efon)?(?:nr|nummer)?|ruf(?:nr|nummer)|r(?:ü|ue)ckruf(?:nr|nummer)?|handy(?:nr|nummer)?|mobil(?:nr|nummer)?"
# „Melder: Max Muster, 09282 …“ bis zum Zeilenende
_ANGABE = re.compile(rf"[ \t,;(/-]*\b(?:{_WER}|{_TEL})\b\.?[ \t]*[:=][^\n]*", re.IGNORECASE)
_TEL_OHNE = re.compile(rf"\b(?:{_TEL})\b\.?[ \t]*(?:unter[ \t]*)?\+?\d[\d \t/()\-]{{3,}}\d", re.IGNORECASE)
_NUMMER = re.compile(r"(?<![\d.,])(?:\+\d{2}|0)[ \t]?(?:\(0\)[ \t]?)?\d(?:[ \t/()\-]{0,3}\d){5,}(?![\d.])")


def ohne_melder(text: str) -> str:
    """Text ohne beschriftete Personenangaben und ohne Telefonnummern.

    Ein Name, der ohne Beschriftung mitten im Satz steht, ist nicht erkennbar.
    Dafür kann die EAFüSt den Text für Externe je Einsatz selbst festlegen.
    """
    if not text:
        return ""
    text = _ANGABE.sub("", text)
    text = _TEL_OHNE.sub("", text)
    text = _NUMMER.sub("", text)
    zeilen = [re.sub(r"[ \t]{2,}", " ", z).strip(" \t,;-") for z in text.split("\n")]
    return "\n".join(z for z in zeilen if z)
