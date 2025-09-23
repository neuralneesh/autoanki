# 🃏 Anki Tagger with Learning Objectives

This project links **Anki cards** to **learning objectives (LOs)** using OpenAI embeddings. It automatically tags cards in your Anki deck with relevance categories so you can browse and review by objective.

---

## ✨ Features

- Export any Anki deck and match its cards against your own list of learning objectives.  
- Uses OpenAI embeddings (`text-embedding-3-small` by default) to measure semantic similarity.  
- Normalizes similarity scores into a 0–100 scale.  
- Auto-tags cards with relevance buckets:
  - `learning::1_highly_relevant` (score ≥ 70)  
  - `learning::2_moderately_relevant` (40 ≤ score < 70)  
  - `learning::3_low_relevance` (score < 40)  
- Generates a new `.apkg` you can re-import into Anki — with tags directly in the **notes**.  

---

## 📦 Requirements

- Python 3.9+  
- Dependencies:
  ```bash
  pip install -r requirements.txt
  ```
- An OpenAI API key (https://platform.openai.com/api-keys):
  ```bash
  export OPENAI_API_KEY="sk-xxxxxxxxxxxxxxxx"
  ```

---

## 📂 Project structure

```
embed_anki_deck.py        # Embed cards from Anki export (.txt with GUIDs)
make_learning_objectives.py  # Create embeddings for your LOs
select_cards.py           # Match cards ↔ LOs, output learning_cards.csv
tag_deck.py               # Apply tags into an .apkg
```

---

## 🚀 Usage

### 1. Export your Anki deck
In Anki:
- Export **Notes** as `.txt` → make sure *Include unique identifier* is checked.  
- Export the **Deck Package** as `.apkg` (this will contain the database + media).

You should now have:
- `anki.txt`  
- `anki_deck.apkg`  

---

### 2. Embed your Anki cards
```bash
python3 embed_anki_deck.py anki.txt anki_embeddings.csv
```

This creates `anki_embeddings.csv` containing each card’s GUID, text, and embeddings.

---

### 3. Prepare your Learning Objectives
Write your LOs in a `.csv` (or use `make_learning_objectives.py` to parse a PDF/notes).

Format should be:

| learning_objective                    |
|---------------------------------------|
| Describe hematopoiesis                |
| Differentiate innate vs adaptive ...  |

Then run:
```bash
python3 make_learning_objectives.py heme_learning_objectives.csv
```

This creates `heme_learning_objectives.csv` with embeddings for each LO.

---

### 4. Match cards to objectives
```bash
python3 select_cards.py anki_embeddings.csv heme_learning_objectives.csv
```

This produces `learning_cards.csv` with:

- `guid`  
- `card`  
- `cosine_sim`  
- `score` (0–100 normalized)  
- `objective`  
- `tag` (e.g. `learning::1_highly_relevant`)

---

### 5. Apply tags to your deck
```bash
python3 tag_deck.py learning_cards.csv anki_deck.apkg
```

What happens:
- Unpacks your `.apkg`  
- If needed, decompresses `collection.anki21b`  
- Updates `notes.tags` for all matched GUIDs  
- Re-packs into `anki_deck_tagged.apkg`

---

### 6. Import back into Anki
- Import `anki_deck_tagged.apkg`.  
- In the Browser, search for:
  - `tag:learning::1_highly_relevant`
  - `tag:learning::2_moderately_relevant`
  - `tag:learning::3_low_relevance`

---

## ⚠️ Notes

- Tags are stored in the **notes table** (not the cards). This means all cards of a note share the same tags.  
- Make sure you check “Update existing notes” (Anki’s default) when importing the tagged `.apkg`.  
- If you see no tags after import, confirm GUIDs in `learning_cards.csv` match those in your `.apkg` (use `sqlite3` to check the `notes` table).  

---

## 🛠 Future ideas

- Add LO text itself as a tag (`LO::Describe hematopoiesis`).  
- Generate a coverage report (how many cards matched per LO).  
- Allow multiple tags per card if several LOs are relevant.  

---

## 🙌 Credits

Based on [zachalmers/Anki_Tagger](https://github.com/zachalmers/Anki_Tagger) with fixes for:  
- OpenAI API v1 (2024+)  
- Faster embedding batching  
- `.anki21b` compression support  
- Direct SQLite updates with guaranteed GUID alignment  
