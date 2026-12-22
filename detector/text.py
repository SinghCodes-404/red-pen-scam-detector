"""The one text clean-up used for training and for live checks, so both see the same thing.

One source had its names, links and phone numbers replaced by placeholders before
publication, and it contains only scams. Left alone, a model would learn "placeholder
means scam" or "bank name means genuine". So links, phones and numbers become the same
marks everywhere, and name placeholders and known brand names are removed everywhere.
Brand names matter in links, where `links.py` checks them exactly.
"""
import re
import unicodedata

from .brands import BRANDS

_URL = re.compile(r"(?:https?\s?:\s?/\s?/\s?|www\s?\.\s?)\S+(?:\s\.\s\S+)*|<url>"
                  r"|(?<![\w@.])(?:[a-z0-9-]+\.)+(?:com|in|net|org|info|xyz|top|co|me|ly|gl|io|app|site|online|shop|vip|icu|cc|club)\b(?:/\S*)?")
_EMAIL = re.compile(r"[\w.+-]+\s?@\s?[\w-]+(?:\s?\.\s?\w+)+|<email_address>")
_PHONE = re.compile(r"<phone_number>|<us_driver_license>|<us_bank_number>|\+?\d[\dx*\s-]{8,}\d")
_BRAND = re.compile(r"\b(?:" + "|".join(sorted({re.escape(t) for b in BRANDS for t in b.tokens} | {
    "axis", "pnb", "sbi yono", "india post", "phone pe", "blue dart", "state bank of india", "hdfc bank",
    "icici bank", "jio", "airtel", "vodafone", "idea", "bsnl", "ocbc", "dbs", "usps", "royal mail", "evri",
    "hermes", "dhl", "fedex", "hsbc", "barclays", "lloyds", "santander", "natwest", "commonwealth bank"},
    key=len, reverse=True)) + r")\b")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text)).lower()
    text = re.sub(r"[\u200b-\u200f\u2060\ufeff\u00ad]", "", text)
    text = _EMAIL.sub(" emailmark ", text)
    text = _URL.sub(" linkmark ", text)
    text = _PHONE.sub(" phonemark ", text)
    text = re.sub(r"<[a-z_]+>", " ", text)
    text = _BRAND.sub(" ", text)
    text = re.sub(r"\d+(?:[.,:/-]\d+)*", "0", text)
    text = re.sub(r"\s+([.,;:!?'’])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()[:1500]
