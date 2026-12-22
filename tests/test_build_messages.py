import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "ml"))
from build_messages import near_duplicate_groups, parse_nus_sql, split, to_class


def test_source_labels_are_read_not_guessed():
    assert to_class("phishing_email", "Phishing Email") == 1
    assert to_class("enron", "ham") == 0
    with pytest.raises(ValueError):
        to_class("enron", "")


def test_near_duplicates_share_a_group():
    a = "Dear customer your account 1234 will be blocked today, call us now to update your details"
    groups = near_duplicate_groups([a, a.replace("1234", "9876"), "Lunch tomorrow at the usual place?"])
    assert groups[0] == groups[1] != groups[2]


def test_split_never_separates_a_group():
    data = pd.DataFrame({"group": [i // 2 for i in range(400)], "source": "s", "label": 0})
    data["split"] = split(data)
    assert (data.groupby("group")["split"].nunique() == 1).all()
    assert set(data["split"]) == {"train", "val", "test"}


def test_nus_parser_handles_escaped_quotes():
    row = "(" + ",".join(["'x'"] * 5 + [r"'I\'m here, (ok)'", "'yes'", "'India'"] + ["'x'"] * 10) + ",7)"
    assert list(parse_nus_sql(row)) == [("I'm here, (ok)", "India")]


def test_masked_and_unmasked_versions_look_the_same():
    from detector.text import normalize
    masked = "Dear <NAMED_ENTITY> user, a/c blocked. Call <PHONE_NUMBER> or open <URL>"
    plain = "Dear SBI user, a/c blocked. Call +91 98765 43210 or open http://sbi-kyc.xyz/a"
    assert normalize(masked) == normalize(plain)
