# VibeCheck

Five-second voice reviews for local shops. A customer scans a code and says how it went in Hindi, English or Hinglish, as a WhatsApp voice note or on a web page. No form, no login. An unhappy customer gets an answer from the shop in the same chat, and only the customer can say it is sorted.

## Run it

Both models are in the repository, so nothing else has to be downloaded.

```bash
pip install -r requirements.txt            # Python 3.13
python -m app.demo                         # optional: a demo shop with made-up reviews
uvicorn app.main:app --port 8000           # http://localhost:8000
```

Or `docker compose up` (the image was built and answered on one test machine). For real phones it must be on **HTTPS**, because browsers refuse the microphone otherwise. Set `PUBLIC_URL` to the public address so the printed codes point to it.

| Setting | What it does |
|---|---|
| `PUBLIC_URL` | address inside QR codes and emails |
| `FORWARDED_ALLOW_IPS` | address of your HTTPS proxy, so spam limits see real visitors |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_USER`, `SMTP_PASS` | turns on alert emails |
| `WA_...` | WhatsApp, see below |
| `VIBE_ASR`, `VIBE_MODEL` | other model folders |
| `VIBE_UNCLEAR` | below this confidence the words are called unclear and no mood is guessed (0.5) |

## What it does

**On WhatsApp (the main way)**
1. The printed code opens a WhatsApp chat with the shop's code typed in. The customer presses send and holds the mic.
2. Happy customers are thanked and asked if the shop may post their words. Unhappy ones get one question that fits, such as "How long did you wait?".
3. The shop's owner gets the complaint on their own WhatsApp: at once if it sounds serious, otherwise after the answer or 5 minutes. They swipe, type, and the customer gets it in the same chat. Neither sees the other's number. The owner page can answer too.
   A happy-sounding review that may still be serious ("expired dawai de di") also alerts the owner, marked "maybe", and the customer is asked if anything went wrong. It is left out of the shop's score until the owner has checked it.
4. Three hours later the customer is asked "Did they sort it out?". **Only their yes closes it:** the button, or a message that is nothing but a yes. "Yes, but it is still dirty" goes to the shop and closes nothing. "Not yet" opens it again. No answer after 3 days is shown as no answer, never as sorted.
5. The owner page shows how many unhappy customers were answered and how many were won back.

One WhatsApp number serves every shop, so a shop needs no Meta account. Sending DELETE removes everything a customer sent.

**On the web page** (for people who want to stay fully anonymous, and used by every code when WhatsApp is not set up)
- Scan, tap once, talk for 5 seconds. The white character on the page changes shape with the voice and that shape stays with the review.
- If the microphone is refused, three faces work instead. Hindi or English page.
- After sending, they can play it, delete it, leave a number for a call back, or let the shop post their words. All optional, and sharing is off unless they turn it on.
- They see the last thing the shop fixed because of reviews.

**For the owner**
- **Today:** the one thing to fix, compared with the period before, and a crowd of the latest reviews to tap and hear. "Needs you" keeps every serious complaint, call-back request and hard-to-hear clip until someone marks it done, with a note. Clearly unhappy reviews from the last 7 days have their own list, because no word list catches everything serious.
- **Fixes:** post what you changed; the page shows complaints on that topic 2 weeks before and since.
- **Ask:** a personal WhatsApp link after a visit or delivery, and who opened and answered. The customer's number is chosen inside WhatsApp and never reaches this server.
- **Show off:** happy words from customers who agreed, as a picture for WhatsApp or Instagram.
- **Codes:** one per counter, table or staff member, each with its own question and a printable poster.
- Emails for serious complaints and call-back requests, and once a day when 3 people were unhappy.
- The Google review link is shown to every customer, whatever they said. Showing it only to happy ones breaks Google's rules.
- Recordings, phone numbers, first names and device marks are deleted after 30 days by default. The words stay.

## Turning on WhatsApp

Whoever runs the server needs a Meta business account, a phone number on the WhatsApp Cloud API, and an app. Set its webhook to `https://YOUR-ADDRESS/whatsapp`, subscribe it to `messages`, then set:

| Setting | What it is |
|---|---|
| `WA_NUMBER` | the number, digits only, such as `919800000000` |
| `WA_PHONE_ID`, `WA_TOKEN` | the phone number ID and a permanent access token |
| `WA_APP_SECRET`, `WA_VERIFY` | the app's secret, and a word you choose for the webhook check |
| `WA_TEMPLATE`, `WA_TEMPLATE_LANG` | optional: an approved template without variables, with a quick-reply button, such as "You have a new message about your visit." |
| `WA_SORTED_AFTER` | seconds between the shop's answer and "Is it sorted?" (10800) |

WhatsApp only allows free messages for 24 hours after a person last wrote. After that a message waits, the owner page says so, and it goes out when they write again. The template, which Meta charges for, asks them to. Without a template, an owner who has not written for a day gets no WhatsApp alerts, so keep email alerts on as well.

## Models

**Speech:** [Oriserve/Whisper-Hindi2Hinglish-Swift](https://huggingface.co/Oriserve/Whisper-Hindi2Hinglish-Swift) (Apache 2.0), used as published, not trained by us. Convert it with
`ct2-transformers-converter --model Oriserve/Whisper-Hindi2Hinglish-Swift --output_dir models/asr --quantization int8 --copy_files tokenizer.json preprocessor_config.json`.

On this 4-core machine, no GPU:

| Speech model | Wrong characters, 20 real Indian English clips | Mood right, 20 clips, crowd noise | Topic score, same clips | Seconds per clip |
|---|---|---|---|---|
| Swift (shipped) | 19% | 90% | 0.79 | 0.7 |
| Apex, same authors | 10% | 95% | 0.85 | 5.6 |
| Whisper small | 19% | 65% | 0.35 | 2.6 to 3.6 |

This table was made with earlier versions of our review model. Across three synthetic voices (60 clips) the shipped pair gets 90% of moods right in quiet, 85% in light noise and 82% in loud crowd noise. The crowd-noise clips in the table are one synthetic Hindi voice with other voices mixed in at 5 dB. Apex is the better choice where a few seconds of delay and about 1 GB more memory are fine: convert it the same way and set `VIBE_ASR`.

**Reviews:** [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) (MIT), fine-tuned by us for mood and six topics. 57 MB, runs on a CPU. Up to 500 held-out reviews per row; each cell is mood accuracy / topic F1.

| Test set | n | Word list | TF-IDF | Same model, untrained | Ours |
|---|---|---|---|---|---|
| Hand-written spoken lines | 113 | 0.33 / 0.41 | 0.66 / 0.72 | 0.65 / 0.44 | **0.89 / 0.77** |
| Restaurant, hotel and food, English | 500 | 0.44 / 0.38 | 0.80 / 0.67 | 0.79 / 0.57 | **0.88 / 0.79** |
| same, Hindi | 500 | 0.13 / 0.12 | 0.73 / 0.54 | 0.74 / 0.55 | **0.82 / 0.73** |
| same, Hinglish | 500 | 0.24 / 0.32 | 0.78 / 0.63 | 0.65 / 0.42 | **0.80 / 0.67** |
| Product reviews, English | 500 | 0.36 | 0.68 | 0.78 | **0.86** |
| same, Hindi | 500 | 0.04 | 0.56 | 0.74 | **0.86** |
| same, Hinglish | 500 | 0.35 | 0.65 | 0.56 | **0.72** |

"Untrained" means the frozen model with a simple classifier on top. Treat the hand-written row as optimistic: phrases were added to training after reading earlier mistakes on it. By topic on those lines (F1): staff 0.74, waiting 0.79, quality 0.69, price 0.82, cleanliness 0.87, place 0.86. Training on real people's words (below) lowered this row from 0.92 to 0.89 and changed the others by 0.01 or less.

**Serious complaints** come from the same model, which also names the kind: health, danger, violence or abuse, theft or fraud, pests or things in food, or asking for the manager. A word list in `app/understand.py` backs it up and gives the owner the exact words. Measured with `model/evaluate_serious.py` on lines whose patterns were kept out of training:

| Lines | n | Word list | Model | Both (shipped) |
|---|---|---|---|---|
| Serious, caught | 115 | 20 | 101 | **102** |
| Harmless but sound alike, flagged by mistake | 99 | 13 | 20 | 22 |
| Real happy reviews, flagged by mistake | 2,881 | 6 | 10 | 13 (0.5%) |

A reviewer wrote 36 lines that an earlier version had not seen: 18 of 18 serious ones caught, 3 of 18 harmless ones flagged.

On our own lines about 1 in 9 is still missed. We wrote these lines ourselves, and used them to pick the training run and the cut-off. The app says it is a best guess and lists the other unhappy reviews beside them.

**On real people's words.** We looked for public reviews and voices with a licence that allows this use, labelled a random sample before the model saw it, and split it by speaker. One half was used to find mistakes and train. The scores are from the other half, whose mistakes were never looked at (`model/evaluate_real.py report CLIPS`):

| Kept-aside half | n | Before | Now |
|---|---|---|---|
| Restaurant reviews in English, mood right | 509 | 442 | **451** |
| of these, taken for the opposite mood | 509 | 59 | **50** |
| Real Hindi voices, mood right from the sound | 71 | 54 | **56** |
| same clips, from the exact words | 71 | 65 | 64 |
| Real injury and danger reports, caught | 37 | 22 | **33** |
| Restaurant reviews that are not serious, flagged by mistake | 500 | 6 | 7 (1%) |

- The voices are people answering a prompt in their own words about food orders, cab rides and products. They are not reviews left in a shop. 71 clips are few, so the small changes there are within chance.
- The injury reports are about products, and the training used other reports from the same source, so 33 of 37 is easier than a shop's real complaints.
- Three stock sentences, such as "Will not be back.", were in both halves and were taken out of this one. No other sentence is in both halves. Five more ("Very bad experience.") also occur in the older training data and were left in.
- The shipped weights are the average of the version before and one trained fully on this data. The full one scored higher here (465 of 512, 42, 58, 62, 36, 11) but got more of our short spoken lines wrong. We chose the average on other tests, before scoring it on this half.
- We found no Hinglish reviews of local shops with a clear licence. Sources and licences: `model/real/SOURCES.md`. Names and contact details were removed from the texts.

Training data: [M-ABSA](https://huggingface.co/datasets/Multilingual-NLP/M-ABSA) (Apache 2.0), the validation part of [IndicSentiment](https://huggingface.co/datasets/ai4bharat/IndicSentiment) (its MTEB copy is marked CC0), and about 9,000 to 10,000 lines per run generated from `model/phrases.py`. Hinglish text is mostly Hindi rewritten in Roman letters by rules. To repeat: `model/build_data.py`, `model/build_serious.py`, `model/build_real.py`, `model/train.py`, `model/train_serious.py`, `model/export.py`, `model/evaluate.py`, `model/eval_speech.py` (needs `requirements-dev.txt`; each file starts with its usage).

## What is not proven

- Clear illness can still be read as a happy mood ("khana khake ulti ho gayi"), and praise with a no in it as unhappy ("kabhi expired saman nahi mila"). The word list raises the alert for the first; the mood itself needs the next training round.
- **WhatsApp has only been tested against a stand-in** (`tests/fake_whatsapp.py`, written from Meta's documentation), never with Meta itself.
- Asking customers one by one from the Ask page is still work by hand. Messaging a list of customers first needs their consent and a paid template, and is not built.
- **No real customer has used it.** No clip was recorded in a real shop. The hand-written lines and the training phrases share an author, which flatters that score.
- Expect about 1 in 10 moods to be wrong in writing and 2 in 10 from a voice, more in noise, and some complaints to come out as happy. That is why every clip can be played and corrected. Corrections are in the CSV export, ready for the next training round.
- Tried in desktop Chrome at phone size. iPhone's audio format is tested on the server only; Safari and in-app browsers (Instagram, WhatsApp) are not.
- Only Hindi, English and Hinglish.
- No password reset yet. SQLite and one worker suit one server, not many.

## Tests

`pip install -r requirements-test.txt`, then `pytest`. It runs the app tests, including one complaint from voice note to "sorted", repeated and unsigned webhooks, an expired voice note and the 24-hour rule. `tests/whatsapp_live.py` sends one real recording through both models. `tests/browser.py` walks through the real pages in Chrome with a sound file as the microphone. `ruff check` and `ruff format` keep the Python tidy.

Fonts: Modak and Hind, SIL Open Font License.

## Licence

No licence has been chosen for this repository yet, so all rights are reserved. Other people's work in it keeps its own licence: see `THIRD_PARTY.md`.
