# Real people's words used here

| Source | Licence | Used for |
|---|---|---|
| [Sentiment Labelled Sentences](https://archive.ics.uci.edu/dataset/331/sentiment+labelled+sentences), Kotzias et al., KDD 2015: 1,000 restaurant and 1,000 product sentences from public reviews | CC BY 4.0, as stated by the UCI page. The sentences first appeared on Yelp and Amazon | mood |
| [IndicVoices-R Hindi](https://huggingface.co/datasets/SPRINGLab/IndicVoices-R_Hindi), a copy of AI4Bharat's [indicvoices_r](https://huggingface.co/datasets/ai4bharat/indicvoices_r): people speaking freely when asked to review a product, or to call a restaurant or cab service | CC BY 4.0, as stated by AI4Bharat. The copy itself states none | voices, mood, topics |
| [SaferProducts.gov reports](https://huggingface.co/datasets/ascorbic/saferproducts-incident-reports), US Consumer Product Safety Commission | public information (CC0 on the copy) | serious complaints |

`real.jsonl` is a random sample, read and labelled by one reader (an AI model) before the model saw it; restaurant moods come from the source. `o` 0 unhappy, 1 mixed, 2 happy, -1 not scored. `a` staff, wait, quality, price, clean, place: 0 not mentioned, 1 bad, 2 good, -1 not labelled. `s` 1 serious.
It is split by speaker. The `report` half gives the scores in the README and is never trained on. `improve`, `more_voice.jsonl` and `heard.jsonl` (the improve half as the speech model wrote it) are for training.
The restaurant and cab calls are spoken by real people, but they were asked to imagine the call. No recording is stored here.

Changes made: texts were sampled, labelled, lower-cased and, for Hindi, also rewritten in Roman letters.
