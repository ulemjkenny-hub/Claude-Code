"""How long a line takes to say, and when a word in it is spoken."""
import re

RATE = {"en": 15.9, "mn": 15.1}  # characters per second: 150 English, 125 Mongolian words per minute
MIN = {"map": 4.5, "document": 4.5, "newspaper": 4.5, "chart": 5.0, "screen": 4.5, "headline": 2.6, "board": 5.0, "detail": 4.5, "timeline": 5.0, "count": 4.5, "compare": 4.5, "quote": 5.0}


def lang(s):
    return "mn" if len(re.findall(r"[А-Яа-яӨөҮүЁё]", s)) > len(re.findall(r"[A-Za-z]", s)) else "en"


def weight(s):
    """Characters as spoken: digits are read out as words, full stops and commas are breaths."""
    n = 0.0
    for tok in re.findall(r"\d[\d.,\s]*\d|\d|[^\d]", s):
        if tok[0].isdigit():
            n += 5.2 * len(re.sub(r"\D", "", tok)) + 2
        elif tok in ".!?…\n":
            n += 7
        elif tok in ",;:—–":
            n += 3.5
        elif tok in "%$₮€£¥":
            n += 7
        else:
            n += 1
    return n


def seconds(s, pace=1.0):
    return weight(s) / RATE[lang(s)] / pace


def norm(s):
    return re.sub(r"\s+", " ", s.lower())


def cue(say, phrase, lead, dur):
    """When the phrase is spoken, or None if the line does not contain it."""
    a, b = norm(say or ""), norm(phrase or "")
    i = a.find(b) if b else -1
    if i < 0:
        return None
    return lead + seconds(a[:i]) / max(seconds(a), 1e-6) * (dur - lead - .5)


def scene_seconds(spec, lead=.35, tail=.55):
    if spec.get("dur"):
        return float(spec["dur"])
    d = seconds(spec.get("say", ""), spec.get("pace", 1.0)) + lead + tail if spec.get("say") else 4.0
    return round(max(d, MIN.get(spec["type"], 3.2)) * 30) / 30
