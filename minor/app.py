"""
app.py - Flask Web Application and REST API
Coordinates file upload, dataset processing, and content-based music recommendation.
"""

import os
import json
import logging
from typing import Optional
from flask import Flask, request, jsonify, render_template, send_from_directory
from werkzeug.utils import secure_filename

from data_processor import DataProcessor, DatasetValidationError
from recommender import MusicRecommender

# Set up logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

app = Flask(__name__)
# Set 16MB max upload file size and auto-reload templates
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

# Global dataset state (in-memory single worker state)
data_processor = DataProcessor()
recommender: Optional[MusicRecommender] = None
is_sample_dataset_loaded = False

# Path to sample dataset
SAMPLE_CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sample_tracks.csv")


def _initialize_recommender():
    """Initializes the MusicRecommender if a cleaned DataFrame exists."""
    global recommender
    if data_processor.cleaned_df is not None and not data_processor.cleaned_df.empty:
        recommender = MusicRecommender(
            tracks_df=data_processor.get_tracks_dataframe(),
            feature_ranges=data_processor.get_feature_ranges()
        )
    else:
        recommender = None


# Automatically load sample dataset on startup if available so users have immediate functionality
if os.path.exists(SAMPLE_CSV_PATH):
    try:
        data_processor.load_and_validate_csv(SAMPLE_CSV_PATH)
        _initialize_recommender()
        is_sample_dataset_loaded = True
        logger.info("Default sample dataset loaded successfully.")
    except Exception as e:
        logger.warning(f"Could not load initial sample dataset: {e}")


@app.route("/")
def index():
    """Renders the main single-page application interface."""
    return render_template("index.html")


@app.route("/health")
def health():
    """Health check endpoint."""
    return jsonify({
        "status": "healthy",
        "dataset_loaded": data_processor.cleaned_df is not None,
        "is_sample_dataset": is_sample_dataset_loaded,
        "tracks_count": len(data_processor.cleaned_df) if data_processor.cleaned_df is not None else 0
    }), 200


@app.route("/api/upload", methods=["POST"])
def upload_csv():
    """
    POST /api/upload
    Receives an uploaded CSV file, validates its schema and data types,
    processes features, and returns descriptive statistics.
    """
    global is_sample_dataset_loaded

    if "file" not in request.files:
        return jsonify({"error": "No file field in request. Please select a CSV file."}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No file selected. Please select a CSV file."}), 400

    filename = secure_filename(file.filename)
    if not filename.lower().endswith(".csv"):
        return jsonify({
            "error": "Invalid file type. Only .csv files are supported.",
            "provided_file": filename
        }), 400

    try:
        file_bytes = file.read()
        if len(file_bytes) == 0:
            return jsonify({"error": "Uploaded file is empty (0 bytes)."}), 400

        # Validate and clean data using data_processor
        stats = data_processor.load_and_validate_csv(file_bytes)
        _initialize_recommender()
        is_sample_dataset_loaded = False

        logger.info(f"Successfully processed uploaded CSV: {filename} ({stats['total_tracks']} tracks).")
        return jsonify({
            "success": True,
            "message": f"Successfully loaded and validated {filename}.",
            "stats": stats
        }), 200

    except DatasetValidationError as dve:
        logger.warning(f"Dataset validation error: {str(dve)}")
        return jsonify({"error": str(dve)}), 400
    except Exception as e:
        logger.error(f"Unexpected error during CSV processing: {str(e)}", exc_info=True)
        return jsonify({"error": "An error occurred while processing the CSV file. Please verify formatting."}), 500


@app.route("/api/sample-data", methods=["POST"])
def load_sample_data():
    """
    POST /api/sample-data
    Loads the demonstration dataset for immediate testing without manual upload.
    """
    global is_sample_dataset_loaded

    if not os.path.exists(SAMPLE_CSV_PATH):
        return jsonify({"error": "Sample dataset file not found on server."}), 404

    try:
        stats = data_processor.load_and_validate_csv(SAMPLE_CSV_PATH)
        _initialize_recommender()
        is_sample_dataset_loaded = True

        return jsonify({
            "success": True,
            "message": "Sample demonstration dataset loaded successfully.",
            "is_sample": True,
            "stats": stats
        }), 200
    except Exception as e:
        logger.error(f"Error loading sample dataset: {e}")
        return jsonify({"error": f"Failed to load sample dataset: {str(e)}"}), 500


@app.route("/api/dataset-info", methods=["GET"])
def get_dataset_info():
    """
    GET /api/dataset-info
    Returns dataset statistics, track counts, feature ranges, and metadata.
    """
    if data_processor.cleaned_df is None or data_processor.cleaned_df.empty:
        return jsonify({
            "status": "not_loaded",
            "message": "No dataset currently loaded. Please upload a CSV file."
        }), 200

    return jsonify({
        "status": "ready",
        "is_sample_dataset": is_sample_dataset_loaded,
        "stats": data_processor.stats
    }), 200


@app.route("/api/genres", methods=["GET"])
def get_genres():
    """
    GET /api/genres
    Returns list of distinct genres in the active dataset with frequencies.
    """
    if data_processor.cleaned_df is None:
        return jsonify({"error": "No dataset currently loaded."}), 400

    genres = data_processor.get_unique_genres()
    return jsonify({
        "total_genres": len(genres),
        "genres": genres
    }), 200


@app.route("/api/feature-ranges", methods=["GET"])
def get_feature_ranges():
    """
    GET /api/feature-ranges
    Returns valid bounds, min, max, median, and step for all audio features.
    """
    if data_processor.cleaned_df is None:
        return jsonify({"error": "No dataset currently loaded."}), 400

    return jsonify({
        "feature_ranges": data_processor.get_feature_ranges()
    }), 200


@app.route("/api/recommend", methods=["POST"])
def recommend_tracks():
    """
    POST /api/recommend
    Generates ranked music recommendations based on user preferences.
    """
    if recommender is None:
        return jsonify({
            "error": "No dataset is currently loaded. Please upload a valid CSV first."
        }), 400

    req_data = request.get_json(silent=True) or {}

    target_features = req_data.get("features", {})
    weights = req_data.get("weights", {})
    genres = req_data.get("genres", [])
    time_signature = req_data.get("time_signature")
    top_k = int(req_data.get("top_k", 10))
    top_k = max(1, min(100, top_k))  # Limit top_k between 1 and 100
    method = req_data.get("method", "weighted_normalized_distance")
    genre_mode = req_data.get("genre_mode", "any")

    if method not in ["weighted_normalized_distance", "cosine_similarity"]:
        method = "weighted_normalized_distance"

    try:
        recommendations = recommender.recommend(
            target_features=target_features,
            weights=weights,
            genres=genres,
            time_signature=time_signature,
            top_k=top_k,
            method=method,
            genre_mode=genre_mode
        )
        return jsonify(recommendations), 200

    except Exception as e:
        logger.error(f"Error during recommendation computation: {str(e)}", exc_info=True)
        return jsonify({"error": f"Failed to compute recommendations: {str(e)}"}), 500


@app.errorhandler(413)
def request_entity_too_large(error):
    """Handles file uploads that exceed MAX_CONTENT_LENGTH."""
    return jsonify({"error": "File size exceeds the 16MB limit. Please upload a smaller CSV."}), 413


@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Resource not found."}), 404


@app.errorhandler(500)
def server_error(error):
    return jsonify({"error": "Internal server error occurred."}), 500


if __name__ == "__main__":
    # Local run on port 5000
    app.run(host="127.0.0.1", port=5000, debug=False)
