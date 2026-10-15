"""
data_processor.py - CSV Validation, Preprocessing, and Dataset Statistics
Handles parsing, schema verification, data cleaning, and feature extraction.
"""

import os
import io
import re
import math
from typing import Dict, List, Tuple, Any, Optional
import pandas as pd
import numpy as np

# Exact required schema column names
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
    "Spotify Track Id"
]

NUMERICAL_AUDIO_FEATURES = [
    "Dance",
    "Acoustic",
    "Instrumental",
    "Valence",
    "Loud (Db)"
]


class DatasetValidationError(Exception):
    """Raised when CSV validation fails critically."""
    pass


def parse_duration_to_seconds(val: Any) -> Optional[float]:
    """
    Parses Duration without assuming units beforehand.
    Supports:
    - String formatted 'mm:ss' or 'hh:mm:ss' (e.g., '3:45', '03:45', '1:02:15')
    - Pure numeric string or number:
        - If >= 1000, typically milliseconds (e.g., 234000 ms -> 234.0 s)
        - If < 1000, typically seconds (e.g., 234.0 s)
    """
    if pd.isna(val):
        return None

    str_val = str(val).strip()
    if not str_val:
        return None

    # Check for time format like 'mm:ss' or 'hh:mm:ss'
    if ":" in str_val:
        parts = str_val.split(":")
        try:
            parts = [float(p) for p in parts]
            if len(parts) == 2:
                # mm:ss
                return parts[0] * 60.0 + parts[1]
            elif len(parts) == 3:
                # hh:mm:ss
                return parts[0] * 3600.0 + parts[1] * 60.0 + parts[2]
        except (ValueError, TypeError):
            return None

    # Try numeric parsing
    try:
        num = float(str_val)
        if math.isnan(num) or math.isinf(num):
            return None
        # Heuristic: duration in milliseconds is almost always > 1000
        # Tracks are rarely shorter than 5 seconds (5000 ms).
        # A value like 240 is 240 seconds (4 minutes); a value like 240000 is 240 seconds.
        if num >= 1000.0:
            return num / 1000.0
        return num
    except (ValueError, TypeError):
        return None


def format_seconds_to_display(seconds: Optional[float]) -> str:
    """Formats duration in seconds to 'm:ss' display format."""
    if seconds is None or math.isnan(seconds) or seconds <= 0:
        return "--:--"
    total_seconds = int(round(seconds))
    mins = total_seconds // 60
    secs = total_seconds % 60
    return f"{mins}:{secs:02d}"


def parse_genres_field(val: Any) -> List[str]:
    """
    Parses the Genres column into a clean, normalized list of genre strings.
    Handles:
    - Comma or semicolon delimited strings: 'rock, indie rock; alternative'
    - Bracketed array strings: "['rock', 'pop']"
    - Single strings: 'pop'
    """
    if pd.isna(val):
        return []

    str_val = str(val).strip()
    if not str_val:
        return []

    # Strip bracket notation if present
    if (str_val.startswith("[") and str_val.endswith("]")) or (str_val.startswith("(") and str_val.endswith(")")):
        str_val = str_val[1:-1]

    # Split by commas, semicolons, or slashes
    raw_genres = re.split(r"[,;/]+", str_val)
    cleaned = []
    for g in raw_genres:
        # Strip quotes and leading/trailing whitespace
        g_clean = g.strip().strip("'\"").strip()
        if g_clean:
            # Capitalize each word nicely for display, but keep clean
            cleaned.append(g_clean.lower())

    return list(dict.fromkeys(cleaned))  # Deduplicate while preserving order


class DataProcessor:
    """
    Handles CSV loading, validation, data cleaning,
    statistics calculation, and feature normalization preparation.
    """

    def __init__(self):
        self.raw_df: Optional[pd.DataFrame] = None
        self.cleaned_df: Optional[pd.DataFrame] = None
        self.stats: Dict[str, Any] = {}
        self.feature_ranges: Dict[str, Dict[str, float]] = {}
        self.unique_genres: List[Dict[str, Any]] = []

    def load_and_validate_csv(self, file_content_or_path: Any) -> Dict[str, Any]:
        """
        Validates and loads a CSV file from a filepath or string/bytes/stream.
        Returns a dictionary with processing summary and statistics.
        """
        # Read CSV into Pandas DataFrame
        try:
            if isinstance(file_content_or_path, (str, os.PathLike)) and os.path.exists(str(file_content_or_path)):
                df = pd.read_csv(file_content_or_path)
            elif isinstance(file_content_or_path, bytes):
                # Try UTF-8 then fallback to latin-1
                try:
                    df = pd.read_csv(io.BytesIO(file_content_or_path), encoding="utf-8")
                except UnicodeDecodeError:
                    df = pd.read_csv(io.BytesIO(file_content_or_path), encoding="latin-1")
            elif hasattr(file_content_or_path, "read"):
                # File-like stream
                df = pd.read_csv(file_content_or_path)
            else:
                raise DatasetValidationError("Invalid file source provided.")
        except pd.errors.EmptyDataError:
            raise DatasetValidationError("The uploaded CSV file is empty.")
        except pd.errors.ParserError as e:
            raise DatasetValidationError(f"CSV parsing error: Malformed data format ({str(e)}).")
        except Exception as e:
            raise DatasetValidationError(f"Could not read CSV file: {str(e)}")

        if df.empty:
            raise DatasetValidationError("The uploaded CSV contains 0 rows of data.")

        # Strip whitespace from column headers
        df.columns = [str(col).strip() for col in df.columns]

        # Check required columns
        missing_columns = [col for col in REQUIRED_COLUMNS if col not in df.columns]
        if missing_columns:
            raise DatasetValidationError(
                f"Missing required columns: {', '.join(missing_columns)}. "
                f"Expected exactly: {', '.join(REQUIRED_COLUMNS)}"
            )

        additional_columns = [col for col in df.columns if col not in REQUIRED_COLUMNS]

        self.raw_df = df.copy()
        cleaned_df, cleaning_report = self._clean_data(df)
        self.cleaned_df = cleaned_df

        # Compute dataset statistics
        self.stats = self._compute_statistics(cleaning_report, additional_columns)
        return self.stats

    def _clean_data(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """Cleans and standardizes dataset features."""
        initial_count = len(df)
        missing_summary = {}

        for col in REQUIRED_COLUMNS:
            missing_summary[col] = int(df[col].isna().sum())

        cleaned = df.copy()

        # 1. Clean Artist column (string, trimmed, fallback to 'Unknown Artist')
        cleaned["Artist"] = cleaned["Artist"].fillna("Unknown Artist").astype(str).str.strip()
        cleaned["Artist"] = cleaned["Artist"].replace("", "Unknown Artist")

        # 2. Spotify Track Id - strictly preserve as string, never convert to number
        cleaned["Spotify Track Id"] = cleaned["Spotify Track Id"].fillna("").astype(str).str.strip()

        # 3. Clean and convert numerical audio features safely
        invalid_numeric_counts = {}
        for feat in NUMERICAL_AUDIO_FEATURES:
            orig_col = cleaned[feat]
            converted = pd.to_numeric(orig_col, errors="coerce")
            nan_count = int(converted.isna().sum()) - missing_summary[feat]
            invalid_numeric_counts[feat] = max(0, nan_count)
            cleaned[feat] = converted

        # 4. Parse Duration into seconds and formatted string
        duration_seconds_series = cleaned["Duration"].apply(parse_duration_to_seconds)
        cleaned["duration_sec"] = duration_seconds_series
        cleaned["duration_display"] = cleaned["duration_sec"].apply(format_seconds_to_display)

        # 5. Clean Time Signature (discrete / integer)
        time_sig_numeric = pd.to_numeric(cleaned["Time Signature"], errors="coerce")
        # Handle invalid time signature by rounding to nearest integer or default 4
        cleaned["Time Signature"] = time_sig_numeric.fillna(4).round().astype(int)

        # 6. Parse Genres into list
        cleaned["genres_list"] = cleaned["Genres"].apply(parse_genres_field)
        cleaned["genres_display"] = cleaned["genres_list"].apply(lambda g: ", ".join(g) if g else "unspecified")

        # 7. Check for rows where all or critical audio features are missing
        # We only drop tracks that have no valid audio features to prevent data loss
        audio_null_counts = cleaned[NUMERICAL_AUDIO_FEATURES].isna().sum(axis=1)
        valid_mask = audio_null_counts < len(NUMERICAL_AUDIO_FEATURES)

        # Impute missing individual values with column median if a track has only 1-2 missing features
        for feat in NUMERICAL_AUDIO_FEATURES:
            median_val = cleaned[feat].median()
            if pd.isna(median_val):
                median_val = 0.0
            cleaned[feat] = cleaned[feat].fillna(median_val)

        dropped_rows_count = int((~valid_mask).sum())
        cleaned = cleaned[valid_mask].copy()

        if cleaned.empty:
            raise DatasetValidationError(
                "No valid tracks found in CSV. All rows lacked required audio features or were severely malformed."
            )

        # 8. Check for duplicates
        duplicate_ids_count = int(cleaned.duplicated(subset=["Spotify Track Id"], keep=False).sum()) if "Spotify Track Id" in cleaned else 0

        # 9. Assign stable track identifiers (e.g. 'Track 1', 'Track 2')
        # This guarantees sorting and filtering do not mutate track identity
        cleaned.reset_index(drop=True, inplace=True)
        cleaned["track_index"] = cleaned.index + 1
        cleaned["track_label"] = cleaned["track_index"].apply(lambda idx: f"Track #{idx}")

        cleaning_report = {
            "initial_track_count": initial_count,
            "valid_track_count": len(cleaned),
            "dropped_invalid_tracks": dropped_rows_count,
            "missing_summary": missing_summary,
            "invalid_numeric_counts": invalid_numeric_counts,
            "duplicate_spotify_ids": duplicate_ids_count
        }

        return cleaned, cleaning_report

    def _compute_statistics(self, cleaning_report: Dict[str, Any], additional_columns: List[str]) -> Dict[str, Any]:
        """Calculates rich descriptive statistics from the cleaned dataset."""
        df = self.cleaned_df
        if df is None or df.empty:
            return {"status": "empty"}

        # Unique artists
        unique_artists = sorted([str(a) for a in df["Artist"].unique() if a != "Unknown Artist"])
        total_unique_artists = len(unique_artists)

        # Extract all unique genres with frequencies
        genre_counts: Dict[str, int] = {}
        for glist in df["genres_list"]:
            for g in glist:
                genre_counts[g] = genre_counts.get(g, 0) + 1

        sorted_genres = sorted(genre_counts.items(), key=lambda x: x[1], reverse=True)
        self.unique_genres = [{"genre": g, "count": count} for g, count in sorted_genres]

        # Calculate numerical audio feature ranges and distribution metrics
        feature_ranges = {}
        for feat in NUMERICAL_AUDIO_FEATURES:
            col = df[feat]
            f_min = float(col.min())
            f_max = float(col.max())
            f_mean = float(col.mean())
            f_median = float(col.median())
            f_std = float(col.std()) if len(col) > 1 else 0.0

            # Guard against min == max
            if f_min == f_max:
                f_max = f_min + 1.0

            feature_ranges[feat] = {
                "min": round(f_min, 4),
                "max": round(f_max, 4),
                "mean": round(f_mean, 4),
                "median": round(f_median, 4),
                "std": round(f_std, 4),
                "step": 0.01 if "Db" not in feat else 0.5
            }

        self.feature_ranges = feature_ranges

        # Time signature distribution
        time_sig_dist = {int(k): int(v) for k, v in df["Time Signature"].value_counts().to_dict().items()}

        stats_data = {
            "status": "ready",
            "total_tracks": len(df),
            "unique_artists_count": total_unique_artists,
            "unique_genres_count": len(self.unique_genres),
            "top_genres": self.unique_genres[:25],
            "all_genres": [item["genre"] for item in self.unique_genres],
            "feature_ranges": feature_ranges,
            "time_signatures": sorted(list(time_sig_dist.keys())),
            "time_signature_distribution": time_sig_dist,
            "cleaning_report": cleaning_report,
            "additional_columns_detected": additional_columns
        }

        return stats_data

    def get_tracks_dataframe(self) -> pd.DataFrame:
        """Returns the cleaned tracks DataFrame."""
        if self.cleaned_df is None:
            raise DatasetValidationError("No dataset has been loaded yet.")
        return self.cleaned_df

    def get_feature_ranges(self) -> Dict[str, Dict[str, float]]:
        """Returns feature min/max/mean/median bounds."""
        return self.feature_ranges

    def get_unique_genres(self) -> List[Dict[str, Any]]:
        """Returns list of distinct genres with track counts."""
        return self.unique_genres
