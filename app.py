"""
app.py - Single-file Content-Based Music Recommendation Backend
Blocks:
  1. Config & Imports
  2. Data Processing (CSV validation, cleaning, stats)
  3. Recommendation Engine (distance / cosine matching + explanations)
  4. Flask App & API Routes
"""

# =============================================================================
# BLOCK 1: CONFIG & IMPORTS
# =============================================================================

import io
import logging
import math
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request
from werkzeug.utils import secure_filename

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

SAMPLE_CSV_PATH = os.path.join(BASE_DIR, "sample_tracks.csv")
WEB_DIR = os.path.join(BASE_DIR, "WEB")

REQUIRED_COLUMNS = [
    "Artist",
    "Duration",
    "Genres",
    "Dance",
    "Acoustic",
    "Instrumental",
    "Valence",
    "Loud (Db)",
    "Time Signature",
    "Spotify Track Id",
]
AUDIO_FEATURES = ["Dance", "Acoustic", "Instrumental", "Valence", "Loud (Db)"]

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


# =============================================================================
# BLOCK 2: DATA PROCESSING
# =============================================================================

class DatasetValidationError(Exception):
    """Raised when uploaded CSV data fails validation."""


def parse_duration_to_seconds(val: Any) -> Optional[float]:
    if pd.isna(val):
        return None
    s = str(val).strip()
    if not s:
        return None
    if ":" in s:
        try:
            parts = [float(p) for p in s.split(":")]
            if len(parts) == 2:
                return parts[0] * 60 + parts[1]
            if len(parts) == 3:
                return parts[0] * 3600 + parts[1] * 60 + parts[2]
        except (ValueError, TypeError):
            return None
    try:
        num = float(s)
        if math.isnan(num) or math.isinf(num):
            return None
        return num / 1000.0 if num >= 1000.0 else num
    except (ValueError, TypeError):
        return None


def format_duration(seconds: Optional[float]) -> str:
    if seconds is None or math.isnan(seconds) or seconds <= 0:
        return "--:--"
    total = int(round(seconds))
    return f"{total // 60}:{total % 60:02d}"


def parse_genres(val: Any) -> List[str]:
    if pd.isna(val):
        return []
    s = str(val).strip()
    if len(s) >= 2 and s[0] in "[(" and s[-1] in "])":
        s = s[1:-1]
    cleaned = [g.strip().strip("'\"").lower() for g in re.split(r"[,;/]+", s)]
    return list(dict.fromkeys(g for g in cleaned if g))


class DataProcessor:
    def __init__(self):
        self.cleaned_df: Optional[pd.DataFrame] = None
        self.stats: Dict[str, Any] = {}
        self.feature_ranges: Dict[str, Dict[str, float]] = {}
        self.unique_genres: List[Dict[str, Any]] = []

    def load_csv(self, source: Any) -> Dict[str, Any]:
        try:
            if isinstance(source, (str, os.PathLike)) and os.path.exists(str(source)):
                df = pd.read_csv(source)
            elif isinstance(source, bytes):
                try:
                    df = pd.read_csv(io.BytesIO(source), encoding="utf-8")
                except UnicodeDecodeError:
                    df = pd.read_csv(io.BytesIO(source), encoding="latin-1")
            elif hasattr(source, "read"):
                df = pd.read_csv(source)
            else:
                raise DatasetValidationError("Invalid file source provided.")
        except pd.errors.EmptyDataError:
            raise DatasetValidationError("The uploaded CSV file is empty.")
        except pd.errors.ParserError as e:
            raise DatasetValidationError(f"CSV parsing error: {e}")
        except DatasetValidationError:
            raise
        except Exception as e:
            raise DatasetValidationError(f"Could not read CSV file: {e}")

        if df.empty:
            raise DatasetValidationError("The uploaded CSV contains 0 rows of data.")

        df.columns = [str(c).strip() for c in df.columns]
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise DatasetValidationError(
                f"Missing required columns: {', '.join(missing)}. "
                f"Expected: {', '.join(REQUIRED_COLUMNS)}"
            )

        extra_cols = [c for c in df.columns if c not in REQUIRED_COLUMNS]
        self.cleaned_df, report = self._clean(df)
        self.stats = self._build_stats(report, extra_cols)
        return self.stats

    def _clean(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        initial_count = len(df)
        missing_summary = {c: int(df[c].isna().sum()) for c in REQUIRED_COLUMNS}
        cleaned = df.copy()

        cleaned["Artist"] = (
            cleaned["Artist"].fillna("Unknown Artist").astype(str).str.strip().replace("", "Unknown Artist")
        )
        cleaned["Spotify Track Id"] = cleaned["Spotify Track Id"].fillna("").astype(str).str.strip()

        invalid_numeric = {}
        for feat in AUDIO_FEATURES:
            converted = pd.to_numeric(cleaned[feat], errors="coerce")
            invalid_numeric[feat] = max(0, int(converted.isna().sum()) - missing_summary[feat])
            cleaned[feat] = converted

        cleaned["duration_sec"] = cleaned["Duration"].apply(parse_duration_to_seconds)
        cleaned["duration_display"] = cleaned["duration_sec"].apply(format_duration)
        cleaned["Time Signature"] = pd.to_numeric(cleaned["Time Signature"], errors="coerce").fillna(4).round().astype(int)
        cleaned["genres_list"] = cleaned["Genres"].apply(parse_genres)
        cleaned["genres_display"] = cleaned["genres_list"].apply(lambda g: ", ".join(g) if g else "unspecified")

        valid_mask = cleaned[AUDIO_FEATURES].isna().sum(axis=1) < len(AUDIO_FEATURES)
        for feat in AUDIO_FEATURES:
            med = cleaned[feat].median()
            cleaned[feat] = cleaned[feat].fillna(0.0 if pd.isna(med) else med)

        dropped = int((~valid_mask).sum())
        cleaned = cleaned[valid_mask].copy().reset_index(drop=True)
        if cleaned.empty:
            raise DatasetValidationError("No valid tracks found in CSV.")

        dup_ids = int(cleaned.duplicated(subset=["Spotify Track Id"], keep=False).sum())
        cleaned["track_index"] = cleaned.index + 1
        cleaned["track_label"] = cleaned["track_index"].apply(lambda i: f"Track #{i}")

        report = {
            "initial_track_count": initial_count,
            "valid_track_count": len(cleaned),
            "dropped_invalid_tracks": dropped,
            "missing_summary": missing_summary,
            "invalid_numeric_counts": invalid_numeric,
            "duplicate_spotify_ids": dup_ids,
        }
        return cleaned, report

    def _build_stats(self, report: Dict[str, Any], extra_cols: List[str]) -> Dict[str, Any]:
        df = self.cleaned_df
        if df is None or df.empty:
            return {"status": "empty"}

        genre_counts: Dict[str, int] = {}
        for glist in df["genres_list"]:
            for g in glist:
                genre_counts[g] = genre_counts.get(g, 0) + 1
        self.unique_genres = [
            {"genre": g, "count": c}
            for g, c in sorted(genre_counts.items(), key=lambda x: x[1], reverse=True)
        ]

        ranges = {}
        for feat in AUDIO_FEATURES:
            col = df[feat]
            f_min, f_max = float(col.min()), float(col.max())
            if f_min == f_max:
                f_max = f_min + 1.0
            ranges[feat] = {
                "min": round(f_min, 4),
                "max": round(f_max, 4),
                "mean": round(float(col.mean()), 4),
                "median": round(float(col.median()), 4),
                "std": round(float(col.std()) if len(col) > 1 else 0.0, 4),
                "step": 0.5 if "Db" in feat else 0.01,
            }
        self.feature_ranges = ranges

        ts_dist = {int(k): int(v) for k, v in df["Time Signature"].value_counts().to_dict().items()}
        artists_count = sum(1 for a in df["Artist"].unique() if a != "Unknown Artist")

        return {
            "status": "ready",
            "total_tracks": len(df),
            "unique_artists_count": artists_count,
            "unique_genres_count": len(self.unique_genres),
            "top_genres": self.unique_genres[:25],
            "all_genres": [item["genre"] for item in self.unique_genres],
            "feature_ranges": ranges,
            "time_signatures": sorted(ts_dist.keys()),
            "time_signature_distribution": ts_dist,
            "cleaning_report": report,
            "additional_columns_detected": extra_cols,
        }


# =============================================================================
# BLOCK 3: RECOMMENDATION ENGINE
# =============================================================================

class MusicRecommender:
    def __init__(self, tracks_df: pd.DataFrame, feature_ranges: Dict[str, Dict[str, float]]):
        self.tracks_df = tracks_df.copy()
        self.feature_ranges = feature_ranges
        self.features = [f for f in AUDIO_FEATURES if f in tracks_df.columns]
        self.norm_matrix = self._normalize_tracks()

    def _scale(self, feat: str, values: np.ndarray) -> np.ndarray:
        bounds = self.feature_ranges[feat]
        spread = bounds["max"] - bounds["min"]
        scaled = (values - bounds["min"]) / spread if spread > 1e-7 else np.full_like(values, 0.5)
        return np.clip(scaled, 0.0, 1.0)

    def _normalize_tracks(self) -> np.ndarray:
        cols = [self._scale(f, self.tracks_df[f].values.astype(float)) for f in self.features]
        return np.column_stack(cols) if cols else np.zeros((len(self.tracks_df), 0))

    def recommend(
        self,
        target_features: Dict[str, float],
        weights: Optional[Dict[str, float]] = None,
        genres: Optional[List[str]] = None,
        time_signature: Optional[int] = None,
        top_k: int = 10,
        method: str = "weighted_normalized_distance",
        genre_mode: str = "any",
    ) -> Dict[str, Any]:
        if self.tracks_df.empty:
            return {"results": [], "total_matched": 0, "genre_relaxed": False, "algorithm_details": "No tracks."}

        target_vec = np.array([
            float(self._scale(f, np.array([target_features.get(f, self.feature_ranges[f]["median"])]))[0])
            for f in self.features
        ])
        w_vec = np.array([max(0.01, float((weights or {}).get(f, 1.0))) for f in self.features])
        sum_w = float(np.sum(w_vec)) or float(len(self.features))

        # Genre filter with automatic fallback
        candidates = np.arange(len(self.tracks_df))
        genre_relaxed, genre_msg = False, ""
        wanted_genres = {g.strip().lower() for g in (genres or []) if g.strip()}
        if wanted_genres:
            mask = [
                wanted_genres.issubset(set(glist)) if genre_mode == "all" else bool(wanted_genres & set(glist))
                for glist in self.tracks_df["genres_list"]
            ]
            matched = np.where(mask)[0]
            if len(matched):
                candidates = matched
            else:
                genre_relaxed = True
                genre_msg = f"No tracks matched genre(s): {', '.join(genres)}. Showing closest overall matches."

        # Discrete time signature filter with automatic fallback
        ts_target = None
        if time_signature is not None:
            try:
                ts_target = int(time_signature)
                ts_mask = self.tracks_df.iloc[candidates]["Time Signature"].values == ts_target
                if np.any(ts_mask):
                    candidates = candidates[ts_mask]
            except (ValueError, TypeError):
                ts_target = None

        matrix = self.norm_matrix[candidates]
        if method == "cosine_similarity":
            sw = np.sqrt(w_vec)
            wc, wu = matrix * sw, target_vec * sw
            u_norm = np.linalg.norm(wu) or 1.0
            c_norms = np.linalg.norm(wc, axis=1)
            c_norms[c_norms < 1e-9] = 1.0
            scores = np.clip((wc @ wu) / (c_norms * u_norm) * 100.0, 0.0, 100.0)
        else:
            dists = np.sqrt(np.maximum(0.0, np.sum(w_vec * ((matrix - target_vec) ** 2), axis=1) / sum_w))
            scores = np.clip((1.0 - dists) * 100.0, 0.0, 100.0)

        results = []
        for rank, pos in enumerate(np.argsort(-scores)[:top_k], start=1):
            row = self.tracks_df.iloc[candidates[pos]]
            sid = str(row["Spotify Track Id"]).strip()
            results.append({
                "rank": rank,
                "track_index": int(row["track_index"]),
                "track_label": str(row["track_label"]),
                "artist": str(row["Artist"]),
                "genres": row["genres_list"],
                "genres_display": str(row["genres_display"]),
                "duration_sec": float(row["duration_sec"]) if pd.notna(row["duration_sec"]) else None,
                "duration_display": str(row["duration_display"]),
                "time_signature": int(row["Time Signature"]),
                "spotify_track_id": sid,
                "spotify_url": f"https://open.spotify.com/track/{sid}" if sid else None,
                "match_score": round(float(scores[pos]), 1),
                "audio_features": {f: round(float(row[f]), 3) for f in self.features},
                "explanation": self._explain(row, matrix[pos], target_vec, target_features, w_vec, wanted_genres, ts_target),
            })

        return {
            "results": results,
            "total_candidates_evaluated": len(candidates),
            "total_dataset_tracks": len(self.tracks_df),
            "genre_relaxed": genre_relaxed,
            "genre_relaxation_message": genre_msg,
            "algorithm_used": method,
        }

    def _explain(self, row, norm_track, target_vec, raw_targets, w_vec, wanted_genres, ts_target) -> Dict[str, Any]:
        breakdown = []
        for j, feat in enumerate(self.features):
            diff = abs(float(norm_track[j] - target_vec[j]))
            breakdown.append({
                "feature": feat,
                "track_value": round(float(row[feat]), 2),
                "target_value": round(float(raw_targets.get(feat, self.feature_ranges[feat]["median"])), 2),
                "proximity_pct": round(max(0.0, (1.0 - diff) * 100.0), 1),
                "weight": round(float(w_vec[j]), 1),
                "diff": diff,
            })

        ordered = sorted(breakdown, key=lambda x: x["diff"])
        overlap = sorted(wanted_genres & set(row["genres_list"]))
        reasons = ([f"Genre match: {', '.join(overlap)}"] if overlap else []) + [
            f"{m['feature']} is {m['proximity_pct']}% aligned (Track: {m['track_value']}, Target: {m['target_value']})"
            for m in ordered[:3]
        ]
        if ts_target is not None:
            actual_ts = int(row["Time Signature"])
            reasons.append(
                f"Matches {ts_target}/4 time signature" if actual_ts == ts_target
                else f"Different meter ({actual_ts}/4 vs {ts_target}/4)"
            )

        worst = ordered[-1] if ordered else None
        divergent = (
            f"Greatest divergence in {worst['feature']} ({worst['proximity_pct']}% alignment)."
            if worst and worst["diff"] > 0.25 else ""
        )
        return {
            "key_reasons": reasons,
            "top_matching_features": ordered[:3],
            "divergent_feature": divergent,
            "overlapping_genres": overlap,
            "feature_breakdown": breakdown,
        }


# =============================================================================
# BLOCK 4: FLASK APP & API ROUTES
# =============================================================================

app = Flask(__name__, template_folder=WEB_DIR, static_folder=WEB_DIR, static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
app.config["TEMPLATES_AUTO_RELOAD"] = True

processor = DataProcessor()
recommender: Optional[MusicRecommender] = None
is_sample_loaded = False


def _rebuild_recommender():
    global recommender
    if processor.cleaned_df is not None and not processor.cleaned_df.empty:
        recommender = MusicRecommender(processor.cleaned_df, processor.feature_ranges)
    else:
        recommender = None


if os.path.exists(SAMPLE_CSV_PATH):
    try:
        processor.load_csv(SAMPLE_CSV_PATH)
        _rebuild_recommender()
        is_sample_loaded = True
        logger.info("Sample dataset loaded on startup.")
    except Exception as exc:
        logger.warning(f"Could not load sample dataset: {exc}")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/health")
def health():
    return jsonify({
        "status": "healthy",
        "dataset_loaded": processor.cleaned_df is not None,
        "is_sample_dataset": is_sample_loaded,
        "tracks_count": len(processor.cleaned_df) if processor.cleaned_df is not None else 0,
    }), 200


@app.route("/api/upload", methods=["POST"])
def upload_csv():
    global is_sample_loaded
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "No file selected. Please select a CSV file."}), 400

    filename = secure_filename(file.filename)
    if not filename.lower().endswith(".csv"):
        return jsonify({"error": "Invalid file type. Only .csv files are supported."}), 400

    raw = file.read()
    if not raw:
        return jsonify({"error": "Uploaded file is empty."}), 400

    try:
        stats = processor.load_csv(raw)
        _rebuild_recommender()
        is_sample_loaded = False
        return jsonify({"success": True, "message": f"Loaded {filename}.", "stats": stats}), 200
    except DatasetValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        logger.exception("Unexpected CSV upload error")
        return jsonify({"error": "Failed to process CSV file."}), 500


@app.route("/api/sample-data", methods=["POST"])
def load_sample_data():
    global is_sample_loaded
    if not os.path.exists(SAMPLE_CSV_PATH):
        return jsonify({"error": "Sample dataset not found on server."}), 404
    try:
        stats = processor.load_csv(SAMPLE_CSV_PATH)
        _rebuild_recommender()
        is_sample_loaded = True
        return jsonify({"success": True, "message": "Sample dataset loaded.", "is_sample": True, "stats": stats}), 200
    except Exception as exc:
        return jsonify({"error": f"Failed to load sample dataset: {exc}"}), 500


@app.route("/api/dataset-info", methods=["GET"])
def dataset_info():
    if processor.cleaned_df is None or processor.cleaned_df.empty:
        return jsonify({"status": "not_loaded", "message": "No dataset loaded."}), 200
    return jsonify({"status": "ready", "is_sample_dataset": is_sample_loaded, "stats": processor.stats}), 200


@app.route("/api/genres", methods=["GET"])
def get_genres():
    if processor.cleaned_df is None:
        return jsonify({"error": "No dataset currently loaded."}), 400
    return jsonify({"total_genres": len(processor.unique_genres), "genres": processor.unique_genres}), 200


@app.route("/api/feature-ranges", methods=["GET"])
def get_feature_ranges():
    if processor.cleaned_df is None:
        return jsonify({"error": "No dataset currently loaded."}), 400
    return jsonify({"feature_ranges": processor.feature_ranges}), 200


@app.route("/api/recommend", methods=["POST"])
def recommend_tracks():
    if recommender is None:
        return jsonify({"error": "No dataset loaded. Please upload a CSV first."}), 400

    data = request.get_json(silent=True) or {}
    method = data.get("method", "weighted_normalized_distance")
    if method not in ("weighted_normalized_distance", "cosine_similarity"):
        method = "weighted_normalized_distance"

    try:
        top_k = max(1, min(100, int(data.get("top_k", 10))))
        result = recommender.recommend(
            target_features=data.get("features", {}),
            weights=data.get("weights", {}),
            genres=data.get("genres", []),
            time_signature=data.get("time_signature"),
            top_k=top_k,
            method=method,
            genre_mode=data.get("genre_mode", "any"),
        )
        return jsonify(result), 200
    except Exception as exc:
        logger.exception("Recommendation error")
        return jsonify({"error": f"Failed to compute recommendations: {exc}"}), 500


@app.errorhandler(413)
def too_large(_error):
    return jsonify({"error": "File exceeds 16MB limit."}), 413


@app.errorhandler(404)
def not_found(_error):
    return jsonify({"error": "Resource not found."}), 404


@app.errorhandler(500)
def server_error(_error):
    return jsonify({"error": "Internal server error."}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
