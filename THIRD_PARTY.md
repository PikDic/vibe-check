# What this repository contains or was trained on

| What | Where | Licence |
|---|---|---|
| [Oriserve/Whisper-Hindi2Hinglish-Swift](https://huggingface.co/Oriserve/Whisper-Hindi2Hinglish-Swift), revision `cd0d4d0` | `models/asr`. **Changed:** converted to CTranslate2 format with 8-bit weights; not retrained | Apache 2.0, `licenses/Apache-2.0.txt` |
| [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) | `models/reviews`. **Changed:** trained further on reviews, new outputs, 8-bit ONNX | MIT, `licenses/MIT-multilingual-e5-small.txt` |
| [M-ABSA](https://huggingface.co/datasets/Multilingual-NLP/M-ABSA) | training and tests | Apache 2.0 |
| IndicSentiment by AI4Bharat | training and tests | [AI4Bharat's own page](https://huggingface.co/datasets/ai4bharat/IndicSentiment) states no licence. Only the [MTEB copy](https://huggingface.co/datasets/mteb/IndicSentiment) says CC0 |
| Sentiment Labelled Sentences, IndicVoices-R, SaferProducts.gov | training and tests, partly stored in `model/real` | see `model/real/SOURCES.md` |
| Modak and Hind fonts | `app/static` | SIL Open Font License 1.1, `licenses/OFL-modak.txt`, `licenses/OFL-hind.txt` |

Python packages are installed from `requirements.txt` and keep their own licences.
