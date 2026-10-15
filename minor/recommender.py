"""
recommender.py - Content-Based Music Recommendation Engine
Implements weighted normalized distance and cosine similarity algorithms,
genre filtering with automatic relaxation, feature weighting,
and transparent evidence-based explanations.
"""

import math
from typing import Dict, List, Any, Optional, Tuple
import numpy as np
import pandas as pd
from data_processor import NUMERICAL_AUDIO_FEATURES


class MusicRecommender:
    """
    Transparent Content-Based Recommender using Weighted Normalized Distance.
    Matches track audio features to user-specified target values.
    """

    def __init__(self, tracks_df: pd.DataFrame, feature_ranges: Dict[str, Dict[str, float]]):
        self.tracks_df = tracks_df.copy()
        self.feature_ranges = feature_ranges
        self.feature_names = [f for f in NUMERICAL_AUDIO_FEATURES if f in tracks_df.columns]
        self._prepare_normalized_matrix()

    def _prepare_normalized_matrix(self):
        """
        Pre-computes min-max normalized feature matrix [N x M]
        where each feature is scaled strictly into [0.0, 1.0].
        This prevents features with large ranges (e.g., Loud (Db))
        from dominating normalized distance calculations.
        """
        norm_matrix = np.zeros((len(self.tracks_df), len(self.feature_names)), dtype=float)

        for j, feat in enumerate(self.feature_names):
            vals = self.tracks_df[feat].values.astype(float)
            f_min = self.feature_ranges[feat]["min"]
            f_max = self.feature_ranges[feat]["max"]
            spread = f_max - f_min
            if spread > 1e-7:
                norm_vals = (vals - f_min) / spread
            else:
                norm_vals = np.full_like(vals, 0.5)
            # Clip safely to [0.0, 1.0]
            norm_matrix[:, j] = np.clip(norm_vals, 0.0, 1.0)

        self.normalized_matrix = norm_matrix

    def recommend(
        self,
        target_features: Dict[str, float],
        weights: Optional[Dict[str, float]] = None,
        genres: Optional[List[str]] = None,
        time_signature: Optional[int] = None,
        top_k: int = 10,
        method: str = "weighted_normalized_distance",
        genre_mode: str = "any"
    ) -> Dict[str, Any]:
        """
        Generates ranked recommendations based on user preferences.

        Parameters:
        - target_features: User's desired feature targets (raw scale)
        - weights: Feature importance weights (default 1.0 each)
        - genres: Optional list of genre filters
        - time_signature: Optional discrete time signature filter/preference
        - top_k: Number of recommendations to return
        - method: 'weighted_normalized_distance' (default) or 'cosine_similarity'
        - genre_mode: 'any' (match any selected) or 'all' (match all selected)

        Returns:
        Dict containing ranked tracks, explanation metadata, and algorithm stats.
        """
        if self.tracks_df.empty:
            return {
                "results": [],
                "total_matched": 0,
                "genre_relaxed": False,
                "algorithm_details": "No tracks in dataset."
            }

        # 1. Normalize user target vector to [0.0, 1.0] using dataset bounds
        user_target_vec = np.zeros(len(self.feature_names), dtype=float)
        for j, feat in enumerate(self.feature_names):
            raw_val = target_features.get(feat, self.feature_ranges[feat]["median"])
            f_min = self.feature_ranges[feat]["min"]
            f_max = self.feature_ranges[feat]["max"]
            spread = f_max - f_min
            if spread > 1e-7:
                norm_target = (raw_val - f_min) / spread
            else:
                norm_target = 0.5
            user_target_vec[j] = np.clip(norm_target, 0.0, 1.0)

        # 2. Extract and sanitize weights
        weights_vec = np.ones(len(self.feature_names), dtype=float)
        if weights:
            for j, feat in enumerate(self.feature_names):
                w = float(weights.get(feat, 1.0))
                # Guard against negative or zero weights
                weights_vec[j] = max(0.01, w)

        sum_w = np.sum(weights_vec)
        if sum_w <= 0:
            weights_vec = np.ones(len(self.feature_names), dtype=float)
            sum_w = len(self.feature_names)

        # 3. Apply Genre Filtering (with transparent fallback/relaxation)
        genre_relaxed = False
        genre_relaxation_message = ""
        candidate_indices = np.arange(len(self.tracks_df))

        if genres and len(genres) > 0:
            selected_genres_norm = set([g.strip().lower() for g in genres if g.strip()])
            if selected_genres_norm:
                matched_mask = []
                for idx, row in self.tracks_df.iterrows():
                    track_genres = set(row["genres_list"])
                    if genre_mode == "all":
                        matched = selected_genres_norm.issubset(track_genres)
                    else:
                        matched = len(selected_genres_norm.intersection(track_genres)) > 0
                    matched_mask.append(matched)

                matched_indices = np.where(matched_mask)[0]
                if len(matched_indices) > 0:
                    candidate_indices = matched_indices
                else:
                    # Genre Relaxation: No tracks matched the requested genres.
                    genre_relaxed = True
                    genre_relaxation_message = (
                        f"No tracks matched the selected genre(s): {', '.join(genres)}. "
                        "Genre filtering was automatically relaxed to recommend the closest "
                        "acoustic feature matches across the entire catalog."
                    )
                    candidate_indices = np.arange(len(self.tracks_df))

        # 4. Discrete Time Signature Handling
        # Musical time signature is a discrete categorical meter (e.g. 3/4, 4/4), not continuous.
        time_sig_relaxed = False
        time_sig_relaxation_message = ""
        time_sig_target = None
        if time_signature is not None:
            try:
                ts_val = int(time_signature)
                time_sig_target = ts_val
                # Check candidate matches for discrete time signature
                cand_ts = self.tracks_df.iloc[candidate_indices]["Time Signature"].values
                ts_mask = (cand_ts == ts_val)
                if np.any(ts_mask):
                    candidate_indices = candidate_indices[ts_mask]
                else:
                    time_sig_relaxed = True
                    time_sig_relaxation_message = (
                        f"No tracks matched requested {ts_val}/4 time signature. "
                        "Meter filter was relaxed."
                    )
            except (ValueError, TypeError):
                time_sig_target = None

        # 5. Compute Similarity / Distance for Candidates
        candidate_matrix = self.normalized_matrix[candidate_indices]
        n_candidates = len(candidate_indices)

        if method == "cosine_similarity":
            # Weighted Cosine Similarity
            sqrt_w = np.sqrt(weights_vec)
            weighted_candidates = candidate_matrix * sqrt_w
            weighted_user = user_target_vec * sqrt_w

            user_norm = np.linalg.norm(weighted_user)
            if user_norm < 1e-9:
                user_norm = 1.0

            cand_norms = np.linalg.norm(weighted_candidates, axis=1)
            cand_norms[cand_norms < 1e-9] = 1.0

            cosine_sims = np.dot(weighted_candidates, weighted_user) / (cand_norms * user_norm)
            scores = np.clip(cosine_sims * 100.0, 0.0, 100.0)
            raw_distances = 1.0 - np.clip(cosine_sims, 0.0, 1.0)
        else:
            # Weighted Normalized Euclidean Distance (Recommended)
            # D = sqrt( sum( w_j * (t_j - u_j)^2 ) / sum(w_j) )
            diffs = candidate_matrix - user_target_vec
            weighted_sq_diffs = np.sum(weights_vec * (diffs ** 2), axis=1) / sum_w
            distances = np.sqrt(np.maximum(0.0, weighted_sq_diffs))
            raw_distances = distances
            scores = np.clip((1.0 - distances) * 100.0, 0.0, 100.0)

        # 6. Rank Candidates
        ranked_order = np.argsort(-scores)  # Highest score first
        top_indices = ranked_order[:top_k]

        results = []
        for rank_pos, idx_in_cands in enumerate(top_indices, start=1):
            original_idx = candidate_indices[idx_in_cands]
            row = self.tracks_df.iloc[original_idx]
            match_score = float(scores[idx_in_cands])
            norm_track_vec = candidate_matrix[idx_in_cands]

            # Generate Evidence-Based Explanation
            explanation_data = self._generate_explanation(
                row=row,
                norm_track_vec=norm_track_vec,
                user_target_vec=user_target_vec,
                target_features=target_features,
                weights_vec=weights_vec,
                selected_genres=genres or [],
                match_score=match_score,
                time_sig_target=time_sig_target
            )

            # Build Result Track Object
            spotify_id = str(row["Spotify Track Id"]).strip()
            spotify_url = f"https://open.spotify.com/track/{spotify_id}" if spotify_id else None

            track_item = {
                "rank": rank_pos,
                "track_index": int(row["track_index"]),
                "track_label": str(row["track_label"]),
                "artist": str(row["Artist"]),
                "genres": row["genres_list"],
                "genres_display": str(row["genres_display"]),
                "duration_sec": float(row["duration_sec"]) if pd.notna(row["duration_sec"]) else None,
                "duration_display": str(row["duration_display"]),
                "time_signature": int(row["Time Signature"]),
                "spotify_track_id": spotify_id,
                "spotify_url": spotify_url,
                "match_score": round(match_score, 1),
                "audio_features": {
                    feat: round(float(row[feat]), 3) for feat in self.feature_names
                },
                "explanation": explanation_data
            }
            results.append(track_item)

        return {
            "results": results,
            "total_candidates_evaluated": n_candidates,
            "total_dataset_tracks": len(self.tracks_df),
            "genre_relaxed": genre_relaxed,
            "genre_relaxation_message": genre_relaxation_message,
            "algorithm_used": method,
            "method_explanation": (
                "Weighted Normalized Euclidean Distance compares track audio features against "
                "user target sliders, scaled into [0, 1] using dataset bounds to prevent feature dominance."
                if method == "weighted_normalized_distance" else
                "Weighted Cosine Similarity evaluates the angle between normalized feature vectors."
            )
        }

    def _generate_explanation(
        self,
        row: pd.Series,
        norm_track_vec: np.ndarray,
        user_target_vec: np.ndarray,
        target_features: Dict[str, float],
        weights_vec: np.ndarray,
        selected_genres: List[str],
        match_score: float,
        time_sig_target: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Creates factual, evidence-based explanations comparing track attributes
        directly with user targets. Avoids claims of emotion or artificial taste learning.
        """
        # Calculate feature-level proximity
        feature_proximities = []
        for j, feat in enumerate(self.feature_names):
            diff = abs(norm_track_vec[j] - user_target_vec[j])
            proximity_pct = max(0.0, (1.0 - diff) * 100.0)
            weight = float(weights_vec[j])
            track_val = float(row[feat])
            target_val = float(target_features.get(feat, self.feature_ranges[feat]["median"]))

            feature_proximities.append({
                "feature": feat,
                "track_value": round(track_val, 2),
                "target_value": round(target_val, 2),
                "proximity_pct": round(proximity_pct, 1),
                "weight": round(weight, 1),
                "diff": diff
            })

        # Sort features by proximity (closest first)
        sorted_by_closeness = sorted(feature_proximities, key=lambda x: x["diff"])
        top_matches = sorted_by_closeness[:3]
        divergent_feature = sorted_by_closeness[-1] if sorted_by_closeness else None

        # Genre evidence
        selected_genres_norm = set([g.strip().lower() for g in selected_genres if g.strip()])
        track_genres = set(row["genres_list"])
        overlapping_genres = list(selected_genres_norm.intersection(track_genres))

        # Time signature evidence
        time_sig_match = None
        if time_sig_target is not None:
            time_sig_match = (int(row["Time Signature"]) == time_sig_target)

        # Build readable summary bullet points
        key_reasons = []
        if overlapping_genres:
            key_reasons.append(f"Genre match: {', '.join(overlapping_genres)}")

        for m in top_matches:
            feat_name = m["feature"]
            key_reasons.append(
                f"{feat_name} is {m['proximity_pct']}% aligned "
                f"(Track: {m['track_value']}, Target: {m['target_value']})"
            )

        if time_sig_match is True:
            key_reasons.append(f"Matches preferred {time_sig_target}/4 time signature")
        elif time_sig_match is False:
            key_reasons.append(f"Different meter ({int(row['Time Signature'])}/4 vs target {time_sig_target}/4)")

        divergent_note = ""
        if divergent_feature and divergent_feature["diff"] > 0.25:
            divergent_note = (
                f"Greatest divergence in {divergent_feature['feature']} "
                f"({divergent_feature['proximity_pct']}% alignment: "
                f"Track has {divergent_feature['track_value']} vs target {divergent_feature['target_value']})."
            )

        return {
            "key_reasons": key_reasons,
            "top_matching_features": top_matches,
            "divergent_feature": divergent_note,
            "overlapping_genres": overlapping_genres,
            "feature_breakdown": feature_proximities
        }
