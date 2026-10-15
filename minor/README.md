# MONOMUSIC // Content-Based Music Recommendation System

A functional, responsive, high-contrast monochrome web application that validates, cleans, analyzes, and recommends music tracks from user-uploaded CSV datasets using weighted normalized audio feature distance and genre filtering.

Built with **Flask**, **Pandas**, **NumPy**, **Scikit-learn**, and a pure **Vanilla HTML5/CSS3/JavaScript** frontend strictly adhering to a **1-bit high-contrast (#000000 and #FFFFFF only)** design system.

---

## 1. Project Overview & Architecture

### Core Design Philosophy
- **Zero Hallucinated Metadata:** The dataset schema does not contain track titles or emotional mood tags. The application maintains stable neutral identifiers (`Track #1`, `Track #2`) and treats the `"Artist"` column strictly as the artist name.
- **Mathematical Transparency:** Recommendations are computed using **Weighted Normalized Euclidean Distance** (or optional Cosine Similarity). Every recommendation includes a breakdown of exact audio feature proximity and divergence.
- **1-Bit Aesthetic:** Exclusively pure black (`#000000`) and pure white (`#FFFFFF`). Zero gray tones, colored accents, gradients, or decorative clutter.
- **Local & Self-Contained:** Runs locally without paid external APIs or cloud databases.

### Directory Structure
```
music-recommendation-system/
├── app.py                     # Flask server routes & REST API endpoints
├── data_processor.py          # CSV validation, cleaning, duration parsing & statistics
├── recommender.py             # Feature normalization, distance computation & explanations
├── requirements.txt           # Project dependencies
├── conftest.py                # Pytest configuration
├── .env.example               # Environment configuration template
├── .gitignore                 # Git ignore rules
├── README.md                  # Complete documentation
├── data/
│   └── sample_tracks.csv      # Demonstration dataset (30 tracks across 15+ genres)
├── templates/
│   └── index.html             # Accessible, semantic single-page application template
├── static/
│   ├── css/
│   │   └── style.css          # Strict #000000 / #FFFFFF responsive stylesheet
│   └── js/
│       └── script.js          # Client-side reactivity, presets, sorting, & favorites
├── tests/
│   ├── test_data_processor.py # CSV parser, duration formats, and schema validation tests
│   ├── test_recommender.py    # Distance calculations, weighting, and ranking tests
│   └── test_app.py            # Flask API endpoint integration tests
└── uploads/                   # Temporary directory for uploaded user CSVs
```

---

## 2. Dataset Schema & Constraints

The application enforces the exact CSV column schema:

| Column Name | Expected Type | Processing & Usage |
| :--- | :--- | :--- |
| `Artist` | String | Identifies the performing artist. Never displayed as song title. |
| `Duration` | Numeric or String | Parsed dynamically (supports milliseconds `210000`, seconds `210`, or `mm:ss` / `hh:mm:ss`). |
| `Genres` | String | Parsed into normalized genre tokens (supports comma/semicolon separation and bracketed lists). |
| `Dance` | Float | Musical danceability (scaled to [0.0, 1.0]). |
| `Acoustic` | Float | Acousticness confidence (scaled to [0.0, 1.0]). |
| `Instrumental` | Float | Instrumentalness confidence (scaled to [0.0, 1.0]). |
| `Valence` | Float | Musical positivity (0.0 to 1.0; not a direct emotion label). |
| `Loud (Db)` | Float | Decibel measurement (typically -60.0 to 0.0 dB). Min-max scaled to prevent scale dominance. |
| `Time Signature` | Integer | Discrete musical meter (e.g. 3, 4, 5). Never treated as a continuous variable. |
| `Spotify Track Id` | String | Preserved as a string identifier. Used for direct links to `open.spotify.com/track/{id}`. Never used as a numerical feature. |

---

## 3. Recommender Algorithm & Formulation

### Why Weighted Normalized Euclidean Distance?
Raw audio features operate across drastically divergent scales (e.g. `Loud (Db)` spans -60 to 0 dB, while `Dance` spans 0 to 1). Applying unnormalized distance functions would cause loudness to overwhelm all other features.

1. **Min-Max Feature Scaling:**
   $$\bar{x}_{i} = \frac{x_{i} - \min_{i}}{\max_{i} - \min_{i}}$$
   Both dataset track features and user targets are normalized into $[0.0, 1.0]$ using active dataset boundaries.

2. **Weighted Normalized Distance:**
   $$D(t, u) = \sqrt{\frac{\sum_{j=1}^{M} w_j \cdot (\bar{t}_j - \bar{u}_j)^2}{\sum_{j=1}^{M} w_j}}$$
   Where $w_j$ represents user priority weight for feature $j$ (range $0.5\times$ to $3.0\times$).

3. **Intuitive Match Percentage:**
   $$\text{Match Score} = \max\left(0, (1.0 - D(t, u)) \times 100\%\right)$$

4. **Discrete Time Signature & Meter Handling:**
   Musical meter (3/4, 4/4) is discrete. The system filters candidate tracks by selected meter. If zero tracks match, it automatically relaxes the meter constraint and alerts the user.

5. **Automatic Genre Relaxation:**
   When filtering by genres, if no catalog tracks match, the recommender automatically relaxes genre constraints to recommend the closest acoustic matches across the catalog, explicitly flagging `genre_relaxed = true`.

---

## 4. REST API Documentation

### `POST /api/upload`
Uploads and validates a user CSV file.
- **Request:** `multipart/form-data` with `file` field (.csv).
- **Max File Size:** 16 MB.
- **Response (200 OK):**
  ```json
  {
    "success": true,
    "message": "Successfully loaded and validated tracks.csv.",
    "stats": {
      "total_tracks": 1500,
      "unique_artists_count": 420,
      "unique_genres_count": 35,
      "feature_ranges": { ... },
      "cleaning_report": { ... }
    }
  }
  ```

### `GET /api/dataset-info`
Retrieves dataset summary statistics, unique artist/genre counts, and data quality audits.

### `GET /api/genres`
Returns list of unique genres present in the dataset with track frequencies.

### `GET /api/feature-ranges`
Returns min, max, mean, and median boundaries for all numerical audio features.

### `POST /api/recommend`
Generates ranked track recommendations.
- **Request Body (`application/json`):**
  ```json
  {
    "features": {
      "Dance": 0.85,
      "Acoustic": 0.10,
      "Instrumental": 0.05,
      "Valence": 0.80,
      "Speech": 0.08,
      "Live": 0.15,
      "Loud (Db)": -5.0
    },
    "weights": {
      "Dance": 2.0,
      "Valence": 1.5
    },
    "genres": ["pop", "disco"],
    "time_signature": 4,
    "top_k": 10,
    "method": "weighted_normalized_distance",
    "genre_mode": "any"
  }
  ```
- **Response (200 OK):**
  ```json
  {
    "results": [
      {
        "rank": 1,
        "track_index": 12,
        "track_label": "Track #12",
        "artist": "Dua Lipa",
        "genres_display": "pop, dance-pop, disco",
        "duration_display": "3:23",
        "time_signature": 4,
        "match_score": 94.2,
        "audio_features": { ... },
        "explanation": {
          "key_reasons": [
            "Genre match: pop, disco",
            "Dance is 96.5% aligned (Track: 0.79, Target: 0.85)"
          ],
          "top_matching_features": [ ... ]
        }
      }
    ],
    "total_candidates_evaluated": 12,
    "genre_relaxed": false
  }
  ```

### `POST /api/sample-data`
Instantly loads the built-in demonstration dataset for one-click testing without a file upload.

### `GET /health`
Returns health check status and track counts.

---

## 5. Local Setup & Execution Instructions

### Prerequisites
- Python 3.9+ (Python 3.10+ recommended)
- `pip` package manager

### Step 1: Clone or Navigate to Project
```bash
cd "music-recommendation-system"
```

### Step 2: Create and Activate Virtual Environment
**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Step 3: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 4: Run the Application
```bash
python app.py
```
The server will start at:
```
http://127.0.0.1:5000
```
Open this address in any modern web browser.

---

## 6. Running Automated Tests

Run the comprehensive pytest suite:
```bash
pytest -v
```

### Test Suite Coverage:
- `tests/test_data_processor.py` (7 tests): Validates CSV loading, missing column rejection, malformed rows handling, duration format parsing (milliseconds, seconds, mm:ss, hh:mm:ss), and negative decibel range extraction.
- `tests/test_recommender.py` (7 tests): Validates score ranking, weight impact, deterministic reproducibility, discrete time signature affinity, cosine similarity alternative, and evidence-based explanation generation.
- `tests/test_app.py` (10 tests): Validates Flask API routes, upload error responses (wrong extension, empty payload), sample data loading, and recommendation endpoints.

**Execution Result:** 24 passed in 2.41s.

---

## 7. Known Limitations & Spotify Integration Notes

1. **Track Title Absence:** The dataset explicitly omits song titles. The application honors this constraint by presenting immutable labels (`Track #X`) and the artist name.
2. **Mood/Emotion Labeling:** The system provides transparent "Acoustic Profile Presets" (e.g. High Energy, Calm & Acoustic), but explicitly notes that these are feature approximations and not psychological emotion classifications.
3. **Spotify Playback:** Spotify IDs are provided as direct links to open tracks in the Spotify web player (`https://open.spotify.com/track/{id}`). Simulated playback or fake streaming is never used. If you wish to extend the backend with Spotify Web API access tokens, specify `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET` in `.env`.
"# MUSIC_RECOMMENDATION_SYSTEM" 
