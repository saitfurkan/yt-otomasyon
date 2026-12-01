"""İngilizce (Noxa) için dil yardımcıları: rakam okunuşu, büyük/küçük harf, tarih ve para kalıpları.
Türkçe kanalda bu modül kullanılmaz; video_pipeline ve grafik kanal.LANG == 'en' iken buraya yönlenir."""
import re

ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
        "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
ORD = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
       "twelve": "twelfth"}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
MONTH_RE = "|".join(m.capitalize() for m in MONTHS)
MULT = {"thousand": 10 ** 3, "million": 10 ** 6, "billion": 10 ** 9, "trillion": 10 ** 12}
CUR_SIGN = {"$": "dollars", "€": "euros", "£": "pounds"}
CUR_WORD = {"dollar": "DOLLARS", "dollars": "DOLLARS", "euro": "EUROS", "euros": "EUROS", "pound": "POUNDS",
            "pounds": "POUNDS", "reais": "REAIS", "real": "REAIS", "pesos": "PESOS", "peso": "PESOS", "yen": "YEN",
            "lira": "LIRA", "rubles": "RUBLES", "rupees": "RUPEES", "yuan": "YUAN"}
COUNT = ("people", "victims", "members", "accounts", "cards", "transactions", "companies", "firms", "banks", "cars",
         "vehicles", "tons", "tonnes", "kilos", "kilograms", "pounds of", "homes", "houses", "phones", "calls",
         "suspects", "defendants", "arrests", "soldiers", "men", "women", "workers", "fighters", "officers", "cases",
         "containers", "shipments", "bets", "matches", "guns", "weapons", "followers", "users", "clients")


def lower(s):
    return s.lower()


def upper(s):
    return s.upper()


def num_words(n):
    """Tam sayı -> İngilizce okunuş (Amerikan: 'and' yok): 1250 -> one thousand two hundred fifty."""
    n = int(n)
    if n < 0:
        return "minus " + num_words(-n)
    if n < 20:
        return ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return TENS[t] + ("-" + ONES[o] if o else "")
    if n < 1000:
        h, r = divmod(n, 100)
        return ONES[h] + " hundred" + (" " + num_words(r) if r else "")
    for big, name in ((10 ** 12, "trillion"), (10 ** 9, "billion"), (10 ** 6, "million"), (10 ** 3, "thousand")):
        if n >= big:
            q, r = divmod(n, big)
            return num_words(q) + " " + name + (" " + num_words(r) if r else "")
    return str(n)


def year_words(n):
    """1987 -> nineteen eighty-seven, 2026 -> twenty twenty-six, 2005 -> two thousand five, 1900 -> nineteen hundred."""
    n = int(n)
    if 2000 <= n <= 2009:
        return num_words(n)
    hi, lo = divmod(n, 100)
    if lo == 0:
        return num_words(hi) + " hundred"
    return num_words(hi) + " " + ("oh-" + ONES[lo] if lo < 10 else num_words(lo))


def ordinal_words(n):
    w = num_words(n)
    head, sep, last = w.rpartition("-") if "-" in w.split()[-1] else w.rpartition(" ")
    if last in ORD:
        last = ORD[last]
    elif last.endswith("y"):
        last = last[:-1] + "ieth"
    else:
        last += "th"
    return head + sep + last


def _dec(s):
    a, _, b = s.partition(".")
    return num_words(int(a)) + " point " + " ".join(ONES[int(c)] for c in b)


def spoken_numbers(text):
    """Rakamları okunuşa çevirir (seslendirme ve hizalama için). Yazım kuralı: sayılar virgüllü (1,500),
    yıllar virgülsüz (1987); para '$40 million'; tarih 'July 21, 2026'."""
    t = text
    t = re.sub(r"\b(\d{1,3}(?:,\d{3})+)(?![\d])", lambda m: m.group(1).replace(",", "") + "⁣", t)   # sayım (yıl değil)
    t = re.sub(r"([$€£])\s?(\d+(?:\.\d+)?)(⁣?)(\s+(?:thousand|million|billion|trillion))?",
               lambda m: m.group(2) + m.group(3) + (m.group(4) or "") + " " + CUR_SIGN[m.group(1)], t)
    t = re.sub(r"(\d)\s?%", r"\1 percent", t)
    t = re.sub(r"\b(\d{1,2}):([0-5]\d)\b", lambda m: num_words(int(m.group(1))) + ("" if m.group(2) == "00" else " " +
               ("oh-" + ONES[int(m.group(2))] if m.group(2).startswith("0") else num_words(int(m.group(2))))), t)
    # 'July 21' / 'July 21,' -> July twenty-first
    t = re.sub(rf"\b({MONTH_RE})\s+(\d{{1,2}})(st|nd|rd|th)?\b", lambda m: m.group(1) + " " + ordinal_words(int(m.group(2))), t)
    t = re.sub(rf"\b(\d{{1,2}})(st|nd|rd|th)?\s+(?=({MONTH_RE})\b)", lambda m: "the " + ordinal_words(int(m.group(1))) + " of ", t)
    t = re.sub(r"\b(\d{1,6})(st|nd|rd|th)\b", lambda m: ordinal_words(int(m.group(1))), t)
    t = re.sub(r"\b(1[1-9]|20)(\d0)s\b", lambda m: year_words(int(m.group(1) + m.group(2)))[:-1] + "ies"
               if year_words(int(m.group(1) + m.group(2))).endswith("y") else year_words(int(m.group(1) + m.group(2))) + "s", t)
    t = re.sub(r"'(\d0)s\b", lambda m: num_words(int(m.group(1)))[:-1] + "ies", t)
    t = re.sub(r"\b(\d+\.\d+)\b", lambda m: _dec(m.group(1)), t)
    t = re.sub(r"\b(1[1-9]\d\d|20\d\d)\b(?!⁣)", lambda m: year_words(int(m.group(1))), t)
    t = re.sub(r"\b(\d{1,13})⁣?", lambda m: num_words(int(m.group(1))), t)
    return t.replace("⁣", "")


def norm_digit(t):
    """Whisper rakam yazarsa tek kelimelik okunuşa çevir (40 -> forty); çok kelimeliyse olduğu gibi bırak."""
    try:
        w = num_words(int(t))
    except Exception:
        return t
    return re.sub(r"[^\w]", "", w) if " " not in w else t


def caption(text):
    """Paragraftan ekrana yazılacak kısa künye: tarih ya da büyük para."""
    m = re.search(rf"\b({MONTH_RE})\s+(\d{{1,2}}),?\s+(\d{{4}})", text)
    if m:
        return f"{m.group(1).upper()} {m.group(2)}, {m.group(3)}"
    m = re.search(r"([$€£])?(\d[\d,.]*)\s+(thousand|million|billion)\s*(dollars|euros|pounds)?", text, re.I)
    if m:
        cur = m.group(1) or ""
        return (cur + m.group(2) + " " + m.group(3) + (" " + m.group(4) if m.group(4) else "")).upper()
    m = re.search(r"\b(19|20)\d{2}\b", text)
    return m.group(0) if m else None


def counter(text):
    m = re.search(r"(?<![\d.,])([$€£])?(\d{1,3})\s+(thousand|million|billion)\b\s*(dollars|euros|pounds)?", text, re.I)
    if m and "," not in text[m.start():m.end() + 1]:
        unit = m.group(3) + (" " + m.group(4) if m.group(4) else (" " + CUR_SIGN[m.group(1)] if m.group(1) else ""))
        return ("sayac", int(m.group(2)), unit.upper())
    return None


# ------------------------------------------------------------------ grafik olayları (sayaç + tarih damgası)
def _num(tok):
    m = re.match(r"^[$€£]?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)", tok)
    if not m:
        return None
    return float(m.group(1).replace(",", ""))


def _low(w):
    return w.lower().strip(".,;:!?…\"'()")


def detect(words, times):
    """İngilizce altyazı kelimelerinden ham olaylar: [(tür, başlangıç_sn, veri)] (seyreltme grafik.py'de)."""
    ev = []
    ww, tt = [], []                       # "$40 million" tek altyazı kelimesiyse parçalarına ayır
    for w, t in zip(words, times):
        for part in w.split():
            ww.append(part)
            tt.append(t)
    words, times = ww, tt
    n = len(words)
    for i, w in enumerate(words):
        lw = _low(w)
        # tarih: July 21, 2026[.,] Place  ya da  21 July 2026, Place
        if lw in MONTHS and i + 2 < n and re.fullmatch(r"\d{1,2},?", words[i + 1].strip(".")) and \
                re.fullmatch(r"\d{4}\W*", words[i + 2]):
            yr = words[i + 2]
            label = f"{w.strip('.,()').upper()} {words[i + 1].strip('.,')}, {yr[:4]}"
            place = []
            if yr.rstrip()[-1:] in ",.":
                for x in words[i + 3:i + 6]:
                    if x[:1].isupper():
                        place.append(x.strip(".,;:"))
                        if x.endswith((".", ",", ";")):
                            break
                    else:
                        break
            ev.append(("damga", times[i][0], {"text": (" ".join(place).upper() + "  ·  " if place else "") + label}))
            continue
        if lw in MONTHS and i > 0 and i + 1 < n and re.fullmatch(r"\d{1,2}", words[i - 1]) and re.fullmatch(r"\d{4}\W*", words[i + 1]):
            yr = words[i + 1]
            label = f"{words[i - 1]} {w.strip('.,()').upper()} {yr[:4]}"
            place = []
            if yr.rstrip()[-1:] in ",.":
                for x in words[i + 2:i + 5]:
                    if x[:1].isupper():
                        place.append(x.strip(".,;:"))
                        if x.endswith((".", ",", ";")):
                            break
                    else:
                        break
            ev.append(("damga", times[i - 1][0], {"text": (" ".join(place).upper() + "  ·  " if place else "") + label}))
            continue
        v = _num(w)
        if v is None:
            continue
        if i > 0 and _low(words[i - 1]) in MONTHS:
            continue
        nxt = [_low(x) for x in words[i + 1:i + 4]]
        mult, j = 1, 0
        if nxt and nxt[0] in MULT:
            mult, j = MULT[nxt[0]], 1
        unit = ""
        if w[:1] in CUR_SIGN:
            unit = CUR_SIGN[w[:1]].upper()
        elif len(nxt) > j and nxt[j] in CUR_WORD:
            unit = CUR_WORD[nxt[j]]
        elif len(nxt) > j:
            unit = next((c.upper() for c in COUNT if nxt[j].startswith(c.split()[0])), "")
        value = v * mult
        is_money = unit in CUR_WORD.values() or unit in ("DOLLARS", "EUROS", "POUNDS")
        if 1100 <= v <= 2100 and mult == 1 and not is_money and "," not in w:
            continue                                         # yıl
        if not ((is_money and value >= 1000) or mult >= 10 ** 6 or (unit and value >= 1000)):
            continue
        ev.append(("sayac", times[i][0], {"value": value, "unit": unit, "decimals": 0}))
    return ev


def merge_tokens(toks):
    """Altyazı eşlemesi için: '$40' + 'million' tek kelime sayılır ('$40 million'), okunuşu 'forty million dollars'."""
    out = []
    for t in toks:
        if out and re.fullmatch(r"[$€£]\d[\d,.]*", out[-1]) and re.fullmatch(r"(thousand|million|billion|trillion)\W*", t, re.I):
            out[-1] = out[-1] + " " + t
        else:
            out.append(t)
    return out
