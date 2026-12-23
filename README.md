# Red Pen

Paste a suspicious message or link. Red Pen walks you through the words that give a scam away, one clue at a time, shows who really owns the link, and says what to do next. It is built with Indian scams in mind: KYC threats, UPI and OTP theft, courier fees, power cut warnings and "digital arrest". It reads English, Hinglish and Hindi.

![A fake SBI message with three marked clues, the second one in focus](docs/desktop.png)

<p><img src="docs/phone.png" width="260" alt="The same result on a phone"> <img src="docs/desktop-hindi.png" width="560" alt="A Hindi scam message with its first clue in focus"></p>

**[Try it online](https://red-pen-scam-detector.vercel.app)**

## Run it

Needs Python 3.12 and Node 22 or newer.

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cd web && npm install && npm run build && cd ..
.venv/bin/uvicorn server.main:app --port 8017
```

Open http://localhost:8017. To run the tests: `pip install pytest httpx`, then `python -m pytest`, and `npm test` inside `web`.

## How a check works

1. **Links.** Every link is found and split to show the part somebody registered. A rule layer compares it with the real domains of 23 brands and catches borrowed names, swapped letters (`paypa1`), misspellings, look-alike alphabets, bare IP addresses and `@` tricks. A model then scores how much the link resembles known phishing: gradient boosting on 26 features, averaged with character n-grams of the website name.
2. **Wording.** Patterns in three language styles find the trick being used, such as asking for an OTP. "Never share your OTP" is recognised as a genuine warning.
3. **Message model.** A multilingual MiniLM, cut from 250,002 to 39,569 word pieces and stored in 8 bits (38 MB), scores the text as normal, advertising or scam.
4. **Verdict.** Each finding adds points. No model can call something a scam alone. It takes one strong, checkable fact or two signs that agree.
5. **Online look-up, only when asked.** Domain age comes from the public registry (RDAP). Redirects are followed one hop at a time, and every address is checked to be public before connecting, so a link cannot steer the server into a private network.

The app never says "safe". Messages are not stored or logged.

## How good is it?

### Links

The limit was set on validation data to flag 1% of real links. "Old model" is the first version of this project, a random forest trained on 2,400 made-up links.

| Test set | Links | Phishing caught | Real links wrongly flagged | Old model caught | Old model wrongly flagged |
| --- | --- | --- | --- | --- | --- |
| PhreshPhish, later dates, unseen domains | 61,076 | **73.6%** | 1.1% | 28.0% | 1.7% |
| PhiUSIIL, website names only | 14,683 | **50.5%** | 1.4% | 7.1% | 0.0% |
| PhishTank, Nov 2025 | 184 | **54.3%** | 2.2% | 32.6% | 0.0% |
| Hannousse, 2020 | 8,858 | **44.9%** | 6.5% | 36.0% | 9.5% |

These are for the model alone, without rules or look-ups.

### Messages

| Model | Reported scam texts caught | Genuine Indian texts called scam |
| --- | --- | --- |
| TF-IDF with a linear model | 55.4% | 2.8% |
| **MiniLM (used)** | **63.9%** | **1.8%** |

The scam texts are 929 held-out messages from the IMC 2025 smishing collection. The genuine texts are 109 real Indian bank, OTP, delivery and personal messages, so 1.8% is 2 messages. Links are blanked out in the scam collection, so the link checks could not help here.

### What it cannot do yet

- **It depends on having seen genuine Indian texts.** With that source left out of training, the model wrongly called 52% of those messages scams. Other unfamiliar styles may be hit the same way.
- **It misses about a third of reported scam texts** when judged on wording alone. Some of that collection's "scam" messages are not scams, which lowers the figure by an unknown amount.
- **Hindi and Hinglish are not measured on real scams.** No open collection exists. The Hinglish training examples were written by AI and are never used for testing.
- **Fraudulent job adverts** are mostly missed (12.5% caught).

## What went wrong the first time

The first message model reported 83% recall. Its data script had not recognised the label columns of two email sources, so it had guessed their labels from a list of 15 keywords, and about 20,900 of 87,550 were wrong. Measured against the real labels, recall was 18%. The first link model scored 100% on made-up links and caught about a third of real ones.

What changed:

- An unknown label now stops the data build.
- Near-duplicate messages are removed before splitting, so a repeated campaign cannot sit in both training and test.
- Shortcuts are looked for and closed. In PhiUSIIL every real link is a bare home page, while in PhreshPhish real links nearly always have a path. So scheme and `www.` are ignored, and half the real links are cut to their home page in training. In the smishing collection names are blanked out, so known brand names are removed from every source.
- Each model is also tested on sources and dates it never saw.

## Rebuild the models

`requirements-dev.txt` has the extra packages. The scripts in `ml/` run in this order: `fetch_urls.py`, `build_messages.py`, `train_links.py`, `prune_minilm.py`, `train_messages.py`, `export_messages.py`, `evaluate_system.py`. Data is not included.

## Data

[IMC 2025 Smishing](https://github.com/reportsmishing/Smishing-Dataset-IMC25) (CC BY 4.0) · [PhreshPhish](https://huggingface.co/datasets/phreshphish/phreshphish) (CC BY 4.0, for anti-phishing research) · [Indian Scam SMS, synthetic](https://huggingface.co/datasets/Ridham115/indian-scam-sms-synthetic-audited) (CC BY 4.0) · Revised Indian SMS, from [SMISH_DT](https://github.com/MarazMia/SMISH_DT) (no licence stated, not redistributed) · [UCI SMS Spam](https://archive.ics.uci.edu/dataset/228/sms+spam+collection) · NUS SMS Corpus · Enron-Spam · Phishing Email · Fake Job Postings · [PhiUSIIL](https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset) · [Hannousse and Yahiouche](https://data.mendeley.com/datasets/c2gw7fy2j4/3) · PhishTank. Base model: [Multilingual MiniLM](https://huggingface.co/microsoft/Multilingual-MiniLM-L12-H384) (MIT).
