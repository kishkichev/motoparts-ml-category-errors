# Finding mislabeled products with machine learning

Final project for the **ReDI School ML & AI course** (Demo Day, 9 December 2026).

**Motopartner** is my contextual search engine for off-road motorcycle parts. It collects about **700,000 products from 35 online shops** and links them to manufacturer catalogs. Every product needs a category, such as "rear sprocket" or "brake pads". About 42,000 products get their category from a manufacturer part number, and these are almost always right. About 190,000 others get it from hand-written rules (synonym dictionary, phrases, similar names), and 3–5% of those are wrong. That is too many to check by hand.

This project trains a classifier on the labels I can trust. It then **flags products whose category the model confidently disputes**, grouped by the rule that produced them, so that a whole faulty rule can be fixed at once. A human reviews the flags, and the decisions go back into training.

## Results

| | |
|---|---|
| Accuracy on unseen parts (80/20 split grouped by part number) | **~98%** |
| Human-reviewed flags that were real errors | **66% of 2,877** |
| Confirmed category errors found | **~1,900 products in 106 rules** |
| Final model, 100 new random flags | **77–80% real errors**, 13–14% false alarms |

![Precision of the flags, from the first model to the final one](docs/images/flag_precision_progress.png)

The first model was poor: only 27 of 100 flags were real errors. Most of the improvement came from **better training data, not from model tuning**:

1. **Biased teachers.** In many categories the part-number labels came almost entirely from one brand, so the model learned the brand instead of the part. Adding diverse hand labels fixed most of this.
   ![Teacher brand bias](docs/images/teacher_brand_bias.png)
2. **Human in the loop.** I reviewed all 2,877 flags. The decisions became new training labels.
3. **Feature experiments.** The catalog section of the part number gave more precise flags without losing errors. Shop, URL section and price did not help enough.
   ![Feature experiments](docs/images/feature_experiments.png)
4. **Systematic errors are easier to catch.** Rules with 30+ flags had 82% real errors, rules with 1–3 flags only 36%. So the big batches get checked first.
   ![Precision by confidence and batch size](docs/images/precision_by_confidence_and_batch.png)

## Method

```
35 shops (scraped)  ─┐
                     ├─► project database (derived.db) ─► categories by part number + by rules
manufacturer catalogs┘                                         │
                                                                ▼
         trusted labels: part numbers + hand labels + review decisions ("teachers")
                                                                │
                                                                ▼
        TF-IDF (words + 3–5 letter pieces of the title, brand, catalog section)
                     → logistic regression, 378 categories, ~50,000 examples
                                                                │
                                                                ▼
   flag = model gives our category ≤ 0.1 and another category ≥ 0.5 → group by rule → human review
```

- **Model:** scikit-learn `LogisticRegression` (`saga` solver; the default needed more than 8 GB RAM) on about 70,000 TF-IDF features.
- **Character pieces** handle typos, Russian word endings and Latin/Cyrillic spellings.
- **Honest evaluation:** `GroupShuffleSplit` and `GroupKFold` by part number, so the same part sold by five shops never appears in both train and test.

## Repository

| path | what |
|---|---|
| `notebooks/demo_on_sample.ipynb` | **runnable demo** on the public sample: grouped 5-fold CV (~98% accuracy) and flags, runs in seconds |
| `data/sample_products.csv` | 2,000 products from 20 categories (1,200 labeled by part number, 800 by rules), anonymized, no prices or links |
| `notebooks/ML_category_errors.ipynb` | the full story: data, teachers, model, honest test, challenges, human review, feature experiments, results (outputs included) |
| `src/ml_check.py` | production version that runs after every database build and writes a review file |
| `src/catalog_categories.py` | helper used by `ml_check.py` (which sources count as OEM catalogs, which products are not teachers) |
| `data/ml_gold.db` | ~5,300 hand labels for categories without part-number teachers |
| `data/ml_gold2.csv` | ~700 hand labels fixing the one-brand bias and known false-alarm batches |
| `data/ml_gold_review.csv` | decisions from reviewing all 2,877 flags, as training labels |
| `data/ml_gold3.csv` | 70 labels for master cylinders and steel clutch plates |
| `data/human_review_flags.csv` | the 2,877 reviewed flags with model confidence and decision |
| `data/manual_check_100.csv`, `data/manual_check_final_100.csv` | random 100-flag checks of the second and the final model |
| `docs/demo_day_slides.pdf`, `docs/speaker_notes.md` | 5-minute Demo Day presentation |

## Data notes

- The product database (`derived.db`, ~1 GB) and the shop scrapers are **not published**. The full notebook is committed with its outputs so it can be read on GitHub without running it. `demo_on_sample.ipynb` runs on the small public sample instead.
- Shop names are replaced with `shop_01` … `shop_35`. The data files contain no prices and no links.
- Product titles and category names are in Russian, because the shops are Russian-language. Code comments in `src/` are in Russian too.

## How to run

**Demo on the public sample** (no database needed):

```bash
pip install -r requirements.txt
jupyter notebook notebooks/demo_on_sample.ipynb
```

**Full notebook** (needs the private database):

```bash
# copy derived.db to data/
jupyter notebook notebooks/ML_category_errors.ipynb   # ~4 min; RUN_SLOW = True adds 5-fold CV and feature experiments (~40 min)
```

## What I would do next

- Fix the 106 rules that caused most of the errors.
- Use the model to categorize products that have no category yet, but only when it is very confident, with a quick human check.
- Move from TF-IDF to multilingual sentence embeddings and compare on the same grouped split.

## Tech

Python · pandas · NumPy · SciPy · scikit-learn · matplotlib · SQLite

---

Ivan Kishkichev · Hamburg · [github.com/kishkichev](https://github.com/kishkichev)
