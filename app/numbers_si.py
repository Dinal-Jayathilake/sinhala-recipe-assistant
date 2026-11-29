"""Turn digits in a Sinhala spoken script into Sinhala number words, deterministically.

The model writes speech with digits ("විනාඩි 5ක්", "අංශක 180ට"); we spell them out here, so a
spoken number can never disagree with the written one (feasibility test: the model wrote
176°C in the text but said 160 in words).
"""
from __future__ import annotations

import re

ONES = {0: "බිංදුව", 1: "එක", 2: "දෙක", 3: "තුන", 4: "හතර", 5: "පහ", 6: "හය", 7: "හත", 8: "අට", 9: "නවය"}
TEENS = {10: "දහය", 11: "එකොළහ", 12: "දොළහ", 13: "දහතුන", 14: "දාහතර", 15: "පහළොව", 16: "දාසය", 17: "දාහත",
         18: "දහඅට", 19: "දහනවය"}
TENS_ALONE = {20: "විස්ස", 30: "තිහ", 40: "හතළිහ", 50: "පනහ", 60: "හැට", 70: "හැත්තෑව", 80: "අසූව", 90: "අනූව"}
TENS_COMB = {20: "විසි", 30: "තිස්", 40: "හතළිස්", 50: "පනස්", 60: "හැට", 70: "හැත්තෑ", 80: "අසූ", 90: "අනූ"}
HUND_COMB = {1: "එකසිය", 2: "දෙසිය", 3: "තුන්සිය", 4: "හාරසිය", 5: "පන්සිය", 6: "හයසිය", 7: "හත්සිය", 8: "අටසිය", 9: "නවසිය"}
HUND_ALONE = {1: "සියය", 2: "දෙසීය", 3: "තුන්සීය", 4: "හාරසීය", 5: "පන්සීය", 6: "හයසීය", 7: "හත්සීය", 8: "අටසීය", 9: "නවසීය"}
THOU_COMB = {1: "එක්දහස්", 2: "දෙදහස්", 3: "තුන්දහස්", 4: "හාරදහස්", 5: "පන්දහස්", 6: "හයදහස්", 7: "හත්දහස්", 8: "අටදහස්", 9: "නවදහස්"}
THOU_ALONE = {1: "දාහ", 2: "දෙදාහ", 3: "තුන්දාහ", 4: "හාරදාහ", 5: "පන්දාහ", 6: "හයදාහ", 7: "හත්දාහ", 8: "අටදාහ", 9: "නවදාහ"}


def _below_100(n: int) -> str:
    if n < 10:
        return ONES[n]
    if n < 20:
        return TEENS[n]
    t, o = n - n % 10, n % 10
    return TENS_ALONE[t] if o == 0 else f"{TENS_COMB[t]} {ONES[o]}"


def int_words(n: int) -> str:
    if n < 0:
        return "ඍණ " + int_words(-n)
    if n < 100:
        return _below_100(n)
    if n < 1000:
        h, rest = divmod(n, 100)
        return HUND_ALONE[h] if rest == 0 else f"{HUND_COMB[h]} {_below_100(rest)}"
    if n < 10000:
        th, rest = divmod(n, 1000)
        return THOU_ALONE[th] if rest == 0 else f"{THOU_COMB[th]} {int_words(rest)}"
    return " ".join(ONES[int(d)] for d in str(n))  # rare; read digit by digit


FRACTIONS = {0.25: "කාල", 0.5: "බාගය", 0.75: "තුන්කාල"}


def num_words(x: float) -> str:
    whole, frac = int(x), round(x - int(x), 3)
    if frac == 0:
        return int_words(whole)
    if whole == 0 and frac in FRACTIONS:
        return FRACTIONS[frac]
    if frac == 0.5:
        return int_words(whole) + "හමාර"
    if frac in (0.25, 0.75):
        return f"{int_words(whole)} {FRACTIONS[frac]}"
    if frac in FRACTIONS:
        return f"{int_words(whole)} {FRACTIONS[frac]}"
    dec = str(frac)[2:]
    return f"{int_words(whole)} දශම {' '.join(ONES[int(d)] for d in dec)}"


UNICODE_FRAC = {"½": "1/2", "¼": "1/4", "¾": "3/4", "⅓": "1/3", "⅔": "2/3"}
NUM = r"(\d+\s+\d+/\d+|\d+(?:\.\d+)?(?:\s*/\s*\d+)?)"


def _to_float(s: str) -> float:
    s = s.strip()
    if " " in s and "/" in s:
        w, f = s.split(None, 1)
        return float(w) + _to_float(f)
    if "/" in s:
        a, b = s.split("/")
        return float(a) / float(b)
    return float(s)


def _join(word: str, suffix: str) -> str:
    """Attach a case suffix written right after the digits: 5ක් -> පහක්, 180ට -> එකසිය අසූවට."""
    return word + suffix


def spell_out(text: str) -> str:
    for k, v in UNICODE_FRAC.items():
        text = text.replace(k, v)
    # temperatures: "180°C" / "180 °C" / "180°"
    text = re.sub(r"(\d+)\s*°\s*C?", lambda m: f"සෙල්සියස් අංශක {m.group(1)}", text)
    text = re.sub(r"\bml\b", "මිලි ලීටර්", text)
    text = re.sub(r"\bkg\b", "කිලෝ", text)
    text = re.sub(r"\bg\b", "ග්‍රෑම්", text)
    text = re.sub(r"\bcm\b", "සෙන්ටිමීටර්", text)

    def rep(m):
        try:
            return _join(num_words(_to_float(m.group(1))), m.group(2) or "")
        except (ValueError, KeyError, ZeroDivisionError):
            return m.group(0)

    # number possibly followed by a Sinhala suffix glued to it (ක්, ට, යි, ...)
    return re.sub(NUM + r"([඀-෿‍]*)", rep, text)


if __name__ == "__main__":
    for t in ["විනාඩි 5ක් බදින්න", "176°C ට රත් කරන්න", "ග්‍රෑම් 140ක්", "තේ හැඳි 1/4ක්", "මේස හැඳි 1.5ක්",
              "අංශක 200ට", "2 1/2 ක්", "පුද්ගලයින් 6 දෙනෙකුට", "ml 240", "1000", "115ක්", "21"]:
        print(t, "->", spell_out(t))
