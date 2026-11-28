"""Challenge 2 (public side): the public knowledge base.
Documents (English and Arabic) are split into passages and indexed (TF-IDF). Agents search them before answering."""

import math
import re
from pathlib import Path

from .text import norm

STOP = set(
    "a an the is are was be to of in on for and or do does i you your my me we our it this that how what "
    "when where can could would should with at by from as about any there please "
    "في من على الى إلى عن هل ما هي هو شو كيف مع بدي ممكن لو او أو يا هيدا هاد هاي".split()
)
MIN_SCORE = 0.2
# Arabizi (and dialect) words mapped to the Arabic words used in the Arabic KB
EXPAND = {
    "se3er": "سعر",
    "se3r": "سعر",
    "as3ar": "سعر",
    "ta3reefe": "سعر",
    "2addesh": "سعر",
    "addesh": "سعر",
    "قديش": "سعر",
    "dawem": "دوام ساعات",
    "bteftah": "دوام",
    "fate7": "دوام",
    "sa3at": "ساعات",
    "doktor": "دكتور اطباء",
    "dktor": "دكتور اطباء",
    "tabib": "دكتور اطباء",
    "fro3": "فرع فروع",
    "fare3": "فرع فروع",
    "elgha2": "الغاء",
    "2alb": "قلب",
    "jildiyye": "جلدية",
    "jeldiyye": "جلدية",
    "heart": "cardiology",
    "skin": "dermatology",
    "kids": "pediatrics",
    "children": "pediatrics",
    "child": "pediatrics",
    "charge": "price",
    "charges": "price",
    "cost": "price",
    "fee": "price",
    "fees": "price",
    "much": "price",
    "cancel": "cancellation",
    "atfal": "اطفال",
    "zyara": "زيارة",
    "ziyara": "زيارة",
    "zyaret": "زيارة",
    "ziyaret": "زيارة",
}
AR_WORD = re.compile(r"[؀-ۿ]")


def _ar(w):
    w = re.sub(r"[ً-ْـ]", "", w)
    w = re.sub("[أإآ]", "ا", w).replace("ة", "ه").replace("ى", "ي")
    return re.sub(r"^(وال|بال|لل|ال)", "", w)


def tokens(text):
    out = []
    for w in re.findall(r"[a-z0-9]+|[؀-ۿ]+", norm(text).lower()):
        for x in EXPAND.get(w, w).split():
            if x in STOP:
                continue
            if AR_WORD.match(x):
                x = _ar(x)
            elif len(x) > 3 and x.endswith("s"):
                x = x[:-1]
            if x:
                out.append(x)
    return out


class KnowledgeBase:
    def __init__(self, folder):
        self.passages = []
        for f in sorted(Path(folder).glob("*.md")):
            lang = "ar" if f.name.endswith(".ar.md") else "en"
            title = f.stem
            for block in re.split(r"\n\s*\n", f.read_text(encoding="utf-8")):
                block = block.strip()
                if not block:
                    continue
                if block.startswith("#"):
                    lines = block.splitlines()
                    title = lines[0].lstrip("# ").strip()
                    block = "\n".join(lines[1:]).strip()
                    if not block:
                        continue
                self.passages.append({"source": f.name, "title": title, "lang": lang, "text": " ".join(block.split())})
        self._index()

    def _index(self):
        docs = [tokens(p["title"] + " " + p["text"]) for p in self.passages]
        n = len(docs)
        df = {}
        for d in docs:
            for w in set(d):
                df[w] = df.get(w, 0) + 1
        self.idf = {w: math.log((n + 1) / (c + 1)) + 1 for w, c in df.items()}
        self.vectors = [self._vec(d) for d in docs]

    def _vec(self, toks):
        v = {}
        for w in toks:
            if w in self.idf:
                v[w] = v.get(w, 0) + self.idf[w]
        return v

    @staticmethod
    def _cos(a, b):
        dot = sum(a[w] * b.get(w, 0) for w in a)
        na = math.sqrt(sum(x * x for x in a.values()))
        nb = math.sqrt(sum(x * x for x in b.values()))
        return dot / (na * nb) if na and nb else 0.0

    def search(self, query, k=1, lang=None):
        q = self._vec(tokens(query))
        scored = sorted(
            ((self._cos(q, v), p) for v, p in zip(self.vectors, self.passages, strict=True) if lang is None or p["lang"] == lang),
            key=lambda x: -x[0],
        )
        return [(s, p) for s, p in scored[:k] if s >= MIN_SCORE]
