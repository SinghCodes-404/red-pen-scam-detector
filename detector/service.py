"""Join the models and the rules into one verdict with reasons tied to exact words.

Every reason adds points. No single model can call something a scam: that takes one
strong, checkable fact, or two independent signs that agree.
"""
import re
from pathlib import Path
from typing import Optional

from . import live
from .link_model import LinkModel
from .links import inspect_text
from .message_model import SCAM, SPAM, MessageModel
from .tactics import find_tactics

SCAM_AT, CAREFUL_AT = 3.0, 1.5
POINTS = {1: 0.5, 2: 1.0, 3: 3.0}  # by reason strength
YOUNG_DAYS = 90

VERDICTS = {
    "scam": ("This looks like a scam",
             "Don't reply, pay or open the link. Block the sender."),
    "careful": ("Be careful with this one",
                "Don't act on it yet. Contact the company or person yourself, using a number or app you already trust."),
    "clear": ("We found no warning signs",
              "That is not a guarantee. If it asks for money, a code or your details, check with the sender another way first."),
}


class Detector:
    def __init__(self, folder: Path):
        self.messages, self.links = MessageModel(folder), LinkModel(folder)

    def check(self, text: str, look_up: bool = False) -> dict:
        reasons, points = [], 0.0
        reports = inspect_text(text)
        # The wording is judged without the links, which have their own checks.
        words = text
        for report in reversed(reports):
            words = words[:report.start] + " " * (report.end - report.start) + words[report.end:]
        has_words = len(re.findall(r"[^\W\d_]{2,}", words)) >= 2

        def add(code, title, detail, strength, start, end, source):
            reasons.append(dict(code=code, title=title, detail=detail, strength=strength,
                                start=start, end=end, quote=text[start:end], source=source))

        # 1. Links
        links, link_points = [], 0.0
        scores = self.links.predict([r.url for r in reports]) if reports else []
        for report, score in zip(reports, scores):
            mine = 0.0
            for reason in report.reasons:
                at = text.find(reason.part, report.start, report.end)
                start, end = (at, at + len(reason.part)) if at >= 0 else (report.start, report.end)
                add(reason.code, LINK_TITLES[reason.code], reason.detail, reason.strength, start, end, "link")
                mine += POINTS[reason.strength]
            resembles = report.official_brand is None and score >= self.links.threshold
            if resembles:
                mine += 1.5
                if not any(r.strength >= 2 for r in report.reasons):
                    add("link_model", "The link resembles known phishing links",
                        f"The website name {report.owner_domain} is built like ones used in past phishing.", 2,
                        report.start, report.end, "link model")
            found = report.to_dict() | dict(score=round(float(score), 3), resembles_phishing=bool(resembles))
            if look_up:
                mine += self._look_up(report, found, add)
            links.append(found)
            link_points = max(link_points, mine)
        points += link_points

        # 2. Wording
        tactics = list(find_tactics(text)) if has_words else []
        for tactic, start, end in tactics:
            add(tactic.code, tactic.title, tactic.detail, tactic.strength, start, end, "wording")
        strong = [t for t, _, _ in tactics if t.strength == 3]
        points += 3.0 if strong else min(2.0, sum(t.points for t, _, _ in tactics))

        # 3. The message model
        chances = self.messages.predict([words if has_words else text])[0] if has_words else None
        model_says = "not used"
        if chances is not None:
            if chances[SCAM] >= self.messages.limits["scam"]:
                model_says, points = "scam", points + 1.5
                if not tactics:
                    start, end = self._telling_part(words, chances[SCAM])
                    add("message_model", "The wording resembles known scams",
                        "Our model learned this from thousands of reported scam messages. It reacted most to this part.",
                        2, start, end, "message model")
            elif chances[SPAM] + chances[SCAM] >= self.messages.limits["unwanted"]:
                model_says = "advertising"
            else:
                model_says = "normal"

        level = "scam" if points >= SCAM_AT else "careful" if points >= CAREFUL_AT else "clear"
        reasons.sort(key=lambda r: (-r["strength"], r["start"]))
        if level == "clear":  # weak signs alone would only worry people
            reasons = [r for r in reasons if r["strength"] == 1 and r["source"] == "link"]
        headline, action = VERDICTS[level]
        if level == "scam" and not links:
            action = "Don't reply, call back or pay. Block the sender."
        return dict(level=level, headline=headline, action=action, advertising=model_says == "advertising",
                    reasons=reasons[:4], more_reasons=reasons[4:], links=links,
                    checks=dict(wording=model_says, links=len(links), looked_up=look_up),
                    points=round(points, 2), model=self.messages.name)

    @staticmethod
    def _look_up(report, found, add) -> float:
        extra, trail = 0.0, live.follow(report.url)
        found["trail"] = trail
        found["age"] = age = live.domain_age(report.owner_domain) if report.owner_domain else None
        if age and age["days"] is not None and age["days"] < YOUNG_DAYS:
            add("new_domain", "The website is brand new",
                f"{report.owner_domain} was registered {age['days']} days ago. Real companies rarely message from new sites.",
                2, report.start, report.end, "online look-up")
            extra += 1.5
        if trail["final"]:
            from .links import inspect
            end = inspect(trail["final"])
            found["leads_to"] = end.owner_domain
            strong = [r for r in end.reasons if r.strength == 3]
            if end.owner_domain != report.owner_domain and strong:
                add("bad_destination", "It leads to a suspicious website", strong[0].detail, 3,
                    report.start, report.end, "online look-up")
                extra += 3.0
        return extra

    def _telling_part(self, text: str, score: float):
        """Leave out one part at a time. The part whose absence lowers the score most is shown."""
        parts = [m for m in re.finditer(r"[^.!?।\n,;]+", text) if len(m[0].strip()) > 2][:12]
        if len(parts) < 2:
            return self._trim(text, 0, len(text))
        without = self.messages.predict([text[:m.start()] + " " + text[m.end():] for m in parts])[:, SCAM]
        best = parts[int(without.argmin())]
        return self._trim(text, best.start(), best.end())

    @staticmethod
    def _trim(text, start, end):
        part = text[start:end]
        return start + len(part) - len(part.lstrip()), end - (len(part) - len(part.rstrip()))


LINK_TITLES = {
    "malformed": "The link is broken", "hidden_destination": "The link hides where it goes",
    "ip_address": "The link is a bare number address", "brand_name": "The link borrows a trusted name",
    "brand_lookalike": "The link imitates a trusted name", "brand_misspelling": "The link misspells a trusted name",
    "unusual_letters": "The link uses unusual letters", "shortener": "The link is shortened",
    "free_hosting": "The site is on free hosting", "odd_port": "The link uses an odd port",
    "many_hyphens": "The site name is unusually long",
}
