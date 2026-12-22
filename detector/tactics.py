"""Tricks scammers use, found as exact words so the app can mark them on the message.

These patterns explain. Only the ones with strength 3 can push a verdict by themselves,
because genuine messages also say "today", "account" or "click".
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Tactic:
    code: str
    title: str
    detail: str
    strength: int
    pattern: re.Pattern

    @property
    def points(self):
        # Threats and "update your details" also appear in genuine notices, so they count less.
        if self.strength == 2 and self.code not in ("threat", "asks_details"):
            return 1.5
        return {1: 0.5, 2: 1.0, 3: 3.0}[self.strength]


def _t(code, title, detail, strength, *patterns):
    return Tactic(code, title, detail, strength, re.compile("|".join(f"(?:{p})" for p in patterns), re.I))


_SECRET = r"(?:otp|one[- ]time password|upi pin|atm pin|m-?pin|pin number|cvv|password|passcode|ओटीपी|पिन)"
TACTICS = (
    _t("asks_secret", "Asks for a secret code",
       "Your bank, courier or UPI app never needs your OTP, PIN, CVV or password. Whoever has it can take your money.", 3,
       rf"\b(?:share|send|tell|give|provide|forward|reply with|confirm|submit|enter|bhej\w*|bata\w*)\b[^.!?\n]{{0,40}}\b{_SECRET}",
       rf"\b{_SECRET}\b[^.!?\n]{{0,25}}\b(?:bhej\w*|bata\w*|share kar\w*|send kar\w*|de do|dijiye|batayen)",
       r"(?:ओटीपी|पिन|पासवर्ड)[^।.!?\n]{0,25}(?:बताएं|बताये|भेजें|भेजो|शेयर करें|साझा करें)"),
    _t("remote_access", "Asks you to install a screen-sharing app",
       "These apps let a stranger see your screen and use your banking apps.", 3,
       r"\b(?:any\s?desk|team\s?viewer|quick\s?support|rust\s?desk|screen[- ]?shar(?:e|ing) app)\b"),
    _t("digital_arrest", "Threatens you with arrest",
       "Police, CBI and customs do not arrest anyone over a call or a message. There is no such thing as a digital arrest.", 3,
       r"\bdigital(?:ly)? arrest\w*", r"\barrest warrant\b", r"\b(?:legal|police|cbi|court) (?:action|case|notice)\b[^.!?\n]{0,50}\b(?:against you|your name|pay|call|contact)\b",
       r"डिजिटल अरेस्ट", r"गिरफ्तार"),
    _t("pay_to_receive", "Asks you to pay before you get something",
       "Real prizes, jobs, loans and deliveries do not ask for a fee first.", 2,
       r"\b(?:registration|processing|customs|clearance|redelivery|re-delivery|security|verification|delivery|joining) (?:fee|fees|charge|charges|deposit)\b",
       r"\bpay\b[^.!?\n]{0,40}\b(?:to (?:release|receive|claim|get)|re-?deliver\w*)\b"),
    _t("prize", "Promises a prize or free money", "You cannot win a draw you never entered.", 2,
       r"\b(?:you(?:'ve| have)? (?:won|been selected)|lottery|lucky (?:draw|winner)|jackpot|claim (?:your|the) (?:prize|reward|cash))\b",
       r"\blottery (?:lagi|jeet\w*)|\bjeet(?:e|a|i|o)? (?:hain|gaye)\b", r"लॉटरी|इनाम जीत"),
    _t("easy_job", "Offers easy money for little work",
       "Paid-task jobs often pay a little first, then ask you to put in your own money.", 2,
       r"\b(?:earn|kama\w*|income)\b[^.!?\n]{0,30}\b(?:daily|per day|a day|weekly|ghar baithe|from home|roz)\b",
       r"\bwork from home\b[^.!?\n]{0,60}(?:rs\.?|₹|inr|\$)\s?\d", r"\b(?:like|rate|review)\b[^.!?\n]{0,20}\b(?:youtube|videos|hotels)\b[^.!?\n]{0,40}\b(?:earn|pay|paid)\b"),
    _t("threat", "Threatens to cut you off",
       "A threat makes people act before they check. Contact the company through its own app or the number on your card or bill.", 2,
       r"\b(?:account|a/c|card|sim|yono|net\s?banking|kyc|wallet|number|electricity|power|connection|parcel|package|service)\b[^.!?\n]{0,60}\b(?:blocked|suspended|deactivated|disconnected|expired?|closed|terminated|frozen|on hold|returned|held)\b",
       r"\b(?:block|band|suspend|disconnect|kat)\s?(?:ho|kar|ja|di)\w*(?:\s?(?:jayega|jayegi|diya|raha|gaya|di jayegi))?",
       r"(?:बंद|ब्लॉक|काट)[^।.!?\n]{0,15}(?:जाएगा|जाएगी|दिया|दी जाएगी|गया)"),
    _t("asks_details", "Wants you to update or confirm your details",
       "Do this only in the official app or by typing the address yourself, never from a message.", 2,
       r"\b(?:update|verify|confirm|complete|validate|re-?activate|link)\b[^.!?\n]{0,30}\b(?:kyc|pan|aadhaa?r|account|details|identity|address|information|bank)\b",
       r"\b(?:kyc|pan card|aadhaa?r)\b[^.!?\n]{0,30}\b(?:update|verify|karen|karein|kare|karo|complete)\b", r"केवाईसी"),
    _t("urgency", "Rushes you", "Scammers set a short deadline so that you do not stop and check.", 1,
       r"\b(?:urgent(?:ly)?|immediately|within \d+ ?(?:hours?|hrs?|minutes?|mins?)|right away|last (?:chance|warning)|final (?:notice|reminder)|today itself|before midnight|tonight|turant|jaldi|aaj hi|abhi)\b",
       r"तुरंत|जल्दी|आज ही"),
    _t("new_number", "Claims to be someone you know on a new number", "Call the person on the number you already have.", 2,
       r"\b(?:hi|hey|hello)\s+(?:mum|mom|dad|mummy|papa|maa)\b[^.!?\n]{0,60}", r"\b(?:this is my|i have a|my) new (?:number|phone)\b"),
    _t("asks_money", "Asks you to send money", "Check with the person or company another way before you pay.", 1,
       r"\b(?:send|transfer|deposit|pay)\b[^.!?\n]{0,25}(?:rs\.?|₹|inr|\$|£|€)\s?\d[\d,.]*", r"\b(?:send|transfer)\b[^.!?\n]{0,20}\b(?:money|funds|bitcoin|crypto|usdt|gift cards?)\b"),
)
# "Never share your OTP" is what genuine banks say.
_NEGATED = re.compile(r"\b(?:never|not|don'?t|dont|mat|na|nahi|avoid|will never)\b[^.!?\n]{0,30}$|(?:न|मत|नहीं)\s*$", re.I)
_NEGATED_AFTER = re.compile(r"^[^.!?।\n]{0,20}(?:\b(?:mat|na|nahi)\b|न |मत )", re.I)


def find_tactics(text: str):
    """Yield (tactic, start, end), at most one per tactic."""
    for tactic in TACTICS:
        for match in tactic.pattern.finditer(text):
            if tactic.code == "asks_secret" and (
                    _NEGATED.search(text[:match.start()]) or _NEGATED.search(match[0]) or
                    re.search(r"\b(?:never|not|don'?t|mat|na|nahi)\b|न |मत ", match[0], re.I) or _NEGATED_AFTER.match(text[match.end():])):
                continue
            yield tactic, match.start(), match.end()
            break
