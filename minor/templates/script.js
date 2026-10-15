/**
 * script.js - Frontend Logic for Content-Based Music Recommender
 * Manages 3-Box Console:
 *   Box 1: Dataset Upload & Acoustic Preferences
 *   Box 2: Monochrome Media Player & Waveform Visualizer
 *   Box 3: Recommendations Output & Ranking
 */

document.addEventListener("DOMContentLoaded", () => {
  // Application State
  const state = {
    datasetInfo: null,
    availableGenres: [],
    featureRanges: {},
    currentResults: [],
    genreRelaxed: false,
    favorites: JSON.parse(localStorage.getItem("mono_favorites") || "[]"),
    // Media Player State
    currentTrackIndex: 0,
    isPlaying: false,
    audioContext: null,
    oscillatorNodes: [],
    playbackTimer: null,
    currentPlaybackSeconds: 0,
    activeTrackDuration: 210,
    isShuffle: false,
    isRepeat: false
  };

  // DOM Elements - Box 1 (Upload & Preferences)
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("csv-file-input");
  const uploadStatus = document.getElementById("upload-status");
  const statusTitle = document.getElementById("status-title");
  const statusBody = document.getElementById("status-body");
  const btnLoadSample = document.getElementById("btn-load-sample");
  const btnHeroSample = document.getElementById("btn-hero-sample");
  const btnReset = document.getElementById("btn-reset-preferences");
  const btnGenerate = document.getElementById("btn-generate");

  const statTracks = document.getElementById("stat-tracks");
  const statArtists = document.getElementById("stat-artists");
  const statGenres = document.getElementById("stat-genres");
  const statTimeSigs = document.getElementById("stat-time-sigs");
  const datasetStateBadge = document.getElementById("dataset-state-badge");

  const preferencesForm = document.getElementById("preferences-form");
  const genreListContainer = document.getElementById("genre-selector-list");
  const genreSearchInput = document.getElementById("genre-search-input");
  const btnSelectAllGenres = document.getElementById("btn-select-all-genres");
  const btnClearGenres = document.getElementById("btn-clear-genres");

  // DOM Elements - Box 2 (Media Player)
  const playerStatusBadge = document.getElementById("player-status-badge");
  const playerTrackLabel = document.getElementById("player-track-label");
  const playerArtist = document.getElementById("player-artist");
  const playerGenres = document.getElementById("player-genres");
  const playerMeter = document.getElementById("player-meter");
  const spotifyEmbedIframe = document.getElementById("spotify-embed-iframe");
  const waveformCanvas = document.getElementById("waveform-canvas");
  const oscillatorState = document.getElementById("oscillator-state");
  const playerCurrentTime = document.getElementById("player-current-time");
  const playerTotalTime = document.getElementById("player-total-time");
  const playerProgressBar = document.getElementById("player-progress-bar");
  const btnPlayerPlay = document.getElementById("btn-player-play");
  const iconPlay = document.getElementById("icon-play");
  const iconPause = document.getElementById("icon-pause");
  const btnPlayerPrev = document.getElementById("btn-player-prev");
  const btnPlayerNext = document.getElementById("btn-player-next");
  const btnPlayerShuffle = document.getElementById("btn-player-shuffle");
  const btnPlayerRepeat = document.getElementById("btn-player-repeat");
  const playerSpotifyLink = document.getElementById("player-spotify-link");

  // DOM Elements - Box 3 (Output & Recommendations)
  const resultsToolbar = document.getElementById("results-toolbar");
  const resultsContainer = document.getElementById("results-container");
  const resultsEmptyState = document.getElementById("results-empty-state");
  const resultsCountText = document.getElementById("results-count-text");
  const resultsAlgoText = document.getElementById("results-algo-text");
  const sortResultsSelect = document.getElementById("sort-results-by");
  const filterMinScoreSelect = document.getElementById("filter-min-score");
  const btnExportResults = document.getElementById("btn-export-results");
  const relaxationBanner = document.getElementById("relaxation-banner");
  const relaxationMessage = document.getElementById("relaxation-message");

  // Favorites & Toast
  const favoritesContainer = document.getElementById("favorites-container");
  const favoritesCountBadge = document.getElementById("favorites-count-badge");
  const btnExportFavorites = document.getElementById("btn-export-favorites");
  const btnClearFavorites = document.getElementById("btn-clear-favorites");
  const toast = document.getElementById("toast");

  // Audio feature slider inputs
  const featureSliders = {
    "Dance": { input: document.getElementById("feat-dance"), display: document.getElementById("val-dance"), unit: "" },
    "Acoustic": { input: document.getElementById("feat-acoustic"), display: document.getElementById("val-acoustic"), unit: "" },
    "Instrumental": { input: document.getElementById("feat-instrumental"), display: document.getElementById("val-instrumental"), unit: "" },
    "Valence": { input: document.getElementById("feat-valence"), display: document.getElementById("val-valence"), unit: "" },
    "Loud (Db)": { input: document.getElementById("feat-loud"), display: document.getElementById("val-loud"), unit: " dB" }
  };

  // --------------------------------------------------------------------------
  // Notification Toast
  // --------------------------------------------------------------------------
  let toastTimer = null;
  function showToast(message) {
    if (toastTimer) clearTimeout(toastTimer);
    toast.textContent = message;
    toast.classList.remove("hidden");
    toastTimer = setTimeout(() => {
      toast.classList.add("hidden");
    }, 3200);
  }

  // --------------------------------------------------------------------------
  // Slider Value Readouts
  // --------------------------------------------------------------------------
  Object.keys(featureSliders).forEach(feat => {
    const item = featureSliders[feat];
    if (item.input && item.display) {
      item.input.addEventListener("input", (e) => {
        const val = parseFloat(e.target.value);
        item.display.textContent = (item.unit ? val.toFixed(1) : val.toFixed(2)) + item.unit;
      });
    }
  });

  // --------------------------------------------------------------------------
  // Acoustic Presets
  // --------------------------------------------------------------------------
  const PRESETS = {
    energetic: { "Dance": 0.85, "Acoustic": 0.05, "Instrumental": 0.10, "Valence": 0.85, "Loud (Db)": -4.5 },
    calm: { "Dance": 0.35, "Acoustic": 0.90, "Instrumental": 0.60, "Valence": 0.25, "Loud (Db)": -16.0 },
    instrumental: { "Dance": 0.40, "Acoustic": 0.50, "Instrumental": 0.90, "Valence": 0.30, "Loud (Db)": -12.0 },
    upbeat: { "Dance": 0.80, "Acoustic": 0.15, "Instrumental": 0.05, "Valence": 0.90, "Loud (Db)": -5.5 },
    somber: { "Dance": 0.30, "Acoustic": 0.80, "Instrumental": 0.40, "Valence": 0.20, "Loud (Db)": -20.0 },
    party: { "Dance": 0.92, "Acoustic": 0.03, "Instrumental": 0.20, "Valence": 0.80, "Loud (Db)": -4.0 }
  };

  document.querySelectorAll(".btn-preset").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".btn-preset").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      const targetVals = PRESETS[btn.dataset.preset];
      if (targetVals) {
        Object.keys(targetVals).forEach(f => {
          if (featureSliders[f]) {
            featureSliders[f].input.value = targetVals[f];
            featureSliders[f].display.textContent = 
              (featureSliders[f].unit ? targetVals[f].toFixed(1) : targetVals[f].toFixed(2)) + featureSliders[f].unit;
          }
        });
        showToast(`Preset loaded: ${btn.textContent.trim()}`);
      }
    });
  });

  // --------------------------------------------------------------------------
  // Reset Preferences
  // --------------------------------------------------------------------------
  btnReset.addEventListener("click", () => {
    document.querySelectorAll(".btn-preset").forEach(b => b.classList.remove("active"));
    const defaults = { "Dance": 0.70, "Acoustic": 0.20, "Instrumental": 0.10, "Valence": 0.60, "Loud (Db)": -8.0 };
    Object.keys(defaults).forEach(f => {
      if (featureSliders[f]) {
        featureSliders[f].input.value = defaults[f];
        featureSliders[f].display.textContent = (featureSliders[f].unit ? defaults[f].toFixed(1) : defaults[f].toFixed(2)) + featureSliders[f].unit;
      }
    });
    document.querySelectorAll(".box-form select[title='Feature Weight']").forEach(s => s.value = "1.0");
    document.querySelectorAll("#genre-selector-list input[type='checkbox']").forEach(cb => cb.checked = false);
    document.getElementById("pref-time-sig").value = "4";
    document.getElementById("pref-top-k").value = "10";
    document.getElementById("pref-algo-method").value = "weighted_normalized_distance";
    showToast("Preferences reset in Box 01.");
  });

  // --------------------------------------------------------------------------
  // BOX 1: Dataset Upload & Sample Loader
  // --------------------------------------------------------------------------
  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });

  ["dragenter", "dragover"].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzone.classList.add("drag-over");
    });
  });

  ["dragleave", "drop"].forEach(eventName => {
    dropzone.addEventListener(eventName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      dropzone.classList.remove("drag-over");
    });
  });

  dropzone.addEventListener("drop", (e) => {
    const files = e.dataTransfer.files;
    if (files.length > 0) handleFileUpload(files[0]);
  });

  fileInput.addEventListener("change", (e) => {
    if (e.target.files.length > 0) handleFileUpload(e.target.files[0]);
  });

  async function loadSampleDataset() {
    btnLoadSample.disabled = true;
    btnLoadSample.textContent = "LOADING...";
    try {
      const res = await fetch("/api/sample-data", { method: "POST" });
      const data = await res.json();
      if (res.ok && data.success) {
        showStatus("SUCCESS", data.message, false);
        renderDatasetInfo(data.stats, true);
        showToast("Demo dataset loaded into Box 01.");
      } else {
        showStatus("ERROR", data.error || "Failed to load sample dataset.", true);
      }
    } catch (err) {
      showStatus("ERROR", `Network failure: ${err.message}`, true);
    } finally {
      btnLoadSample.disabled = false;
      btnLoadSample.textContent = "LOAD DEMO DATASET";
    }
  }

  btnLoadSample.addEventListener("click", loadSampleDataset);
  if (btnHeroSample) btnHeroSample.addEventListener("click", loadSampleDataset);

  async function handleFileUpload(file) {
    if (!file.name.toLowerCase().endsWith(".csv")) {
      showStatus("VALIDATION ERROR", "Only standard .csv files are supported.", true);
      return;
    }

    showStatus("PROCESSING", `Uploading and verifying ${file.name}...`, false);
    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch("/api/upload", { method: "POST", body: formData });
      const data = await res.json();
      if (res.ok && data.success) {
        showStatus("SUCCESS", data.message, false);
        renderDatasetInfo(data.stats, false);
        showToast("Dataset loaded successfully.");
      } else {
        showStatus("ERROR", data.error || "Dataset validation failed.", true);
      }
    } catch (err) {
      showStatus("ERROR", `Upload failed: ${err.message}`, true);
    }
  }

  function showStatus(title, message, isError) {
    uploadStatus.classList.remove("hidden");
    statusTitle.textContent = title;
    statusBody.textContent = message;
    uploadStatus.style.borderLeft = isError ? "5px solid #000000" : "1px solid #000000";
  }

  function renderDatasetInfo(stats, isSample) {
    state.datasetInfo = stats;
    state.availableGenres = stats.top_genres || [];
    state.featureRanges = stats.feature_ranges || {};

    statTracks.textContent = stats.total_tracks;
    statArtists.textContent = stats.unique_artists_count;
    statGenres.textContent = stats.unique_genres_count;
    statTimeSigs.textContent = (stats.time_signatures || []).map(s => s + "/4").join(", ");

    datasetStateBadge.textContent = isSample ? "DEMO DATASET" : "USER CSV";

    renderGenreList(stats.all_genres || []);
  }

  function renderGenreList(genres) {
    if (!genres || genres.length === 0) {
      genreListContainer.innerHTML = '<div class="hint-text">No genres found.</div>';
      return;
    }
    genreListContainer.innerHTML = "";
    genres.forEach(genre => {
      const item = document.createElement("label");
      item.className = "genre-checkbox-item";
      item.dataset.genre = genre.toLowerCase();
      item.innerHTML = `
        <input type="checkbox" name="genres" value="${genre}">
        <span>${genre}</span>
      `;
      genreListContainer.appendChild(item);
    });
  }

  genreSearchInput.addEventListener("input", (e) => {
    const term = e.target.value.toLowerCase().trim();
    const items = genreListContainer.querySelectorAll(".genre-checkbox-item");
    items.forEach(item => {
      item.classList.toggle("hidden", !item.dataset.genre.includes(term));
    });
  });

  btnSelectAllGenres.addEventListener("click", () => {
    genreListContainer.querySelectorAll("input[type='checkbox']").forEach(cb => {
      if (!cb.closest(".genre-checkbox-item").classList.contains("hidden")) cb.checked = true;
    });
  });

  btnClearGenres.addEventListener("click", () => {
    genreListContainer.querySelectorAll("input[type='checkbox']").forEach(cb => cb.checked = false);
  });

  // --------------------------------------------------------------------------
  // Recommendation Request (Box 1 -> Box 3)
  // --------------------------------------------------------------------------
  preferencesForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    btnGenerate.disabled = true;
    btnGenerate.textContent = "COMPUTING MATCHES...";

    const features = {};
    Object.keys(featureSliders).forEach(f => {
      if (featureSliders[f].input) features[f] = parseFloat(featureSliders[f].input.value);
    });

    const weights = {};
    Object.keys(featureSliders).forEach(f => {
      const sel = document.querySelector(`select[name='w_${f}']`);
      if (sel) weights[f] = parseFloat(sel.value);
    });

    const selectedGenres = [];
    genreListContainer.querySelectorAll("input[name='genres']:checked").forEach(cb => {
      selectedGenres.push(cb.value);
    });

    const timeSigVal = document.getElementById("pref-time-sig").value;
    const topK = parseInt(document.getElementById("pref-top-k").value, 10);
    const method = document.getElementById("pref-algo-method").value;

    const payload = {
      features: features,
      weights: weights,
      genres: selectedGenres,
      time_signature: timeSigVal ? parseInt(timeSigVal, 10) : null,
      top_k: topK,
      method: method,
      genre_mode: "any"
    };

    try {
      const res = await fetch("/api/recommend", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await res.json();

      if (res.ok && data.results) {
        state.currentResults = data.results;
        state.genreRelaxed = data.genre_relaxed;

        if (data.genre_relaxed) {
          relaxationBanner.classList.remove("hidden");
          relaxationMessage.textContent = data.genre_relaxation_message;
        } else {
          relaxationBanner.classList.add("hidden");
        }

        renderResults(data.results, method);
        btnExportResults.disabled = false;

        // Auto-load #1 match into Box 2 Media Player!
        if (data.results.length > 0) {
          loadTrackIntoPlayer(data.results[0], 0, false);
        }

        showToast(`Output populated in Box 03 (${data.results.length} matches).`);
      } else {
        showToast(data.error || "Failed to generate recommendations.");
      }
    } catch (err) {
      showToast(`Recommendation error: ${err.message}`);
    } finally {
      btnGenerate.disabled = false;
      btnGenerate.textContent = "GENERATE RECOMMENDATIONS";
    }
  });

  // --------------------------------------------------------------------------
  // BOX 3: Render Recommendation Results
  // --------------------------------------------------------------------------
  function renderResults(tracks, method) {
    if (!tracks || tracks.length === 0) {
      resultsContainer.innerHTML = "";
      resultsContainer.appendChild(resultsEmptyState);
      resultsToolbar.classList.add("hidden");
      return;
    }

    resultsToolbar.classList.remove("hidden");
    resultsCountText.textContent = `${tracks.length} Recommendations`;
    resultsAlgoText.textContent = method === "cosine_similarity" ? "Cosine Similarity" : "Weighted Distance";
    resultsContainer.innerHTML = "";

    tracks.forEach((track, index) => {
      const isFav = isTrackFavorited(track.spotify_track_id || track.track_label);
      const card = document.createElement("article");
      card.className = "track-card";
      card.dataset.index = index;
      card.dataset.trackId = track.spotify_track_id || track.track_label;
      card.dataset.score = track.match_score;
      card.dataset.rank = track.rank;
      card.dataset.artist = track.artist.toLowerCase();
      card.dataset.duration = track.duration_sec || 0;
      card.dataset.dance = track.audio_features.Dance || 0;
      card.dataset.valence = track.audio_features.Valence || 0;

      const expl = track.explanation || {};
      const reasonsList = (expl.key_reasons || []).slice(0, 3).map(r => `<li>${escapeHtml(r)}</li>`).join("");

      const feats = track.audio_features || {};
      const featCells = Object.keys(feats).map(f => `
        <div class="feature-cell">
          <span class="feature-cell-name">${escapeHtml(f)}</span>
          <span class="feature-cell-val">${feats[f]}</span>
        </div>
      `).join("");

      card.innerHTML = `
        <div class="track-card-header">
          <div class="track-identity">
            <span class="track-rank-badge">#${track.rank}</span>
            <span class="track-label">${escapeHtml(track.track_label)}</span>
            <div class="track-artist">
              <span class="artist-prefix">ARTIST:</span>
              ${escapeHtml(track.artist)}
            </div>
          </div>
          <div class="score-display">
            <span class="score-num">${track.match_score}%</span>
            <span class="score-label">MATCH</span>
          </div>
        </div>

        <div class="track-meta-row">
          <span class="meta-pill">${escapeHtml(track.genres_display || "Unspecified")}</span>
          <span class="meta-pill">${escapeHtml(track.duration_display)}</span>
          <span class="meta-pill">${track.time_signature}/4</span>
        </div>

        <div class="card-actions-row">
          <button type="button" class="btn-play-track" data-track-idx="${index}">
            PLAY IN BOX 02 ▷
          </button>
          <button type="button" class="btn-favorite ${isFav ? "active" : ""}" aria-label="Toggle Favorite" title="Save to Favorites">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="#000000" stroke-width="2" aria-hidden="true">
              <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"></path>
            </svg>
          </button>
        </div>

        <div class="features-grid">
          ${featCells}
        </div>

        <div class="explanation-box">
          <div class="explanation-title">MATHEMATICAL EVIDENCE</div>
          <ul class="explanation-bullets">
            ${reasonsList}
          </ul>
        </div>
      `;

      // Play button loads track into Box 2
      card.querySelector(".btn-play-track").addEventListener("click", () => {
        loadTrackIntoPlayer(track, index, true);
        document.getElementById("box-player").scrollIntoView({ behavior: "smooth" });
      });

      // Favorite toggle
      const favBtn = card.querySelector(".btn-favorite");
      favBtn.addEventListener("click", () => toggleFavorite(track, favBtn));

      resultsContainer.appendChild(card);
    });
  }

  // --------------------------------------------------------------------------
  // BOX 2: Monochrome Media Player & Real Web Audio Oscillator
  // --------------------------------------------------------------------------
  function loadTrackIntoPlayer(track, index, startPlayback = false) {
    if (!track) return;
    state.currentTrackIndex = index;
    state.currentPlaybackSeconds = 0;
    state.activeTrackDuration = track.duration_sec || 210;

    playerTrackLabel.textContent = track.track_label;
    playerArtist.textContent = track.artist.toUpperCase();
    playerGenres.textContent = `Genres: ${track.genres_display || "Unspecified"}`;
    playerMeter.textContent = `${track.time_signature}/4 METER`;
    playerTotalTime.textContent = track.duration_display || "3:30";
    playerCurrentTime.textContent = "0:00";
    playerProgressBar.value = 0;

    // Spotify Iframe Embed
    const spotifyId = track.spotify_track_id;
    if (spotifyId) {
      spotifyEmbedIframe.src = `https://open.spotify.com/embed/track/${spotifyId}?utm_source=generator&theme=0`;
      playerSpotifyLink.href = track.spotify_url || `https://open.spotify.com/track/${spotifyId}`;
      playerSpotifyLink.classList.remove("hidden");
    } else {
      playerSpotifyLink.classList.add("hidden");
    }

    if (startPlayback) {
      startAudioPlayback(track);
    } else {
      stopAudioPlayback();
    }
    showToast(`Loaded ${track.track_label} into Box 02.`);
  }

  // Real Web Audio API Synthesizer (Generates authentic audio chords based on track features)
  function startAudioPlayback(track) {
    stopAudioPlayback();

    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!AudioContextClass) {
      showToast("Web Audio API not supported by browser.");
      return;
    }

    if (!state.audioContext) {
      state.audioContext = new AudioContextClass();
    }
    if (state.audioContext.state === "suspended") {
      state.audioContext.resume();
    }

    const ctx = state.audioContext;
    const valence = track.audio_features?.Valence || 0.5;
    const dance = track.audio_features?.Dance || 0.5;

    // Base chord frequencies scaled by Valence (musical positivity: minor vs major chord ratios)
    const baseFreq = 220 + valence * 220; // 220Hz (A3) to 440Hz (A4)
    const chordRatios = valence > 0.5 ? [1.0, 1.25, 1.5, 2.0] : [1.0, 1.2, 1.5, 1.8]; // Major vs Minor

    state.oscillatorNodes = chordRatios.map((ratio, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = i === 0 ? "sine" : (dance > 0.6 ? "triangle" : "sine");
      osc.frequency.setValueAtTime(baseFreq * ratio, ctx.currentTime);

      // Low volume harmonic balance
      gain.gain.setValueAtTime(0.04 / (i + 1), ctx.currentTime);

      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      return { osc, gain };
    });

    state.isPlaying = true;
    playerStatusBadge.textContent = "PLAYING";
    oscillatorState.textContent = `SYNTH ACTIVE (${baseFreq.toFixed(0)}Hz)`;
    iconPlay.classList.add("hidden");
    iconPause.classList.remove("hidden");

    // Start waveform visualizer animation
    startWaveformVisualizer();

    // Progress timer
    state.playbackTimer = setInterval(() => {
      state.currentPlaybackSeconds += 1;
      if (state.currentPlaybackSeconds >= state.activeTrackDuration) {
        if (state.isRepeat) {
          state.currentPlaybackSeconds = 0;
        } else {
          handleNextTrack();
          return;
        }
      }
      updatePlaybackProgress();
    }, 1000);
  }

  function stopAudioPlayback() {
    state.isPlaying = false;
    playerStatusBadge.textContent = "PAUSED";
    oscillatorState.textContent = "AUDIO IDLE";
    iconPlay.classList.remove("hidden");
    iconPause.classList.add("hidden");

    if (state.playbackTimer) {
      clearInterval(state.playbackTimer);
      state.playbackTimer = null;
    }

    if (state.oscillatorNodes.length > 0) {
      state.oscillatorNodes.forEach(({ osc, gain }) => {
        try {
          gain.gain.setValueAtTime(0, state.audioContext.currentTime);
          osc.stop();
          osc.disconnect();
        } catch (e) {}
      });
      state.oscillatorNodes = [];
    }

    stopWaveformVisualizer();
  }

  function updatePlaybackProgress() {
    const mins = Math.floor(state.currentPlaybackSeconds / 60);
    const secs = state.currentPlaybackSeconds % 60;
    playerCurrentTime.textContent = `${mins}:${secs < 10 ? "0" : ""}${secs}`;
    const pct = (state.currentPlaybackSeconds / state.activeTrackDuration) * 100;
    playerProgressBar.value = Math.min(100, pct);
  }

  playerProgressBar.addEventListener("input", (e) => {
    const pct = parseFloat(e.target.value) / 100;
    state.currentPlaybackSeconds = Math.floor(pct * state.activeTrackDuration);
    updatePlaybackProgress();
  });

  // Play / Pause Toggle Button
  btnPlayerPlay.addEventListener("click", () => {
    if (state.isPlaying) {
      stopAudioPlayback();
    } else {
      if (state.currentResults.length > 0) {
        startAudioPlayback(state.currentResults[state.currentTrackIndex]);
      } else {
        showToast("Generate recommendations in Box 01 first.");
      }
    }
  });

  // Transport: Next Track
  function handleNextTrack() {
    if (state.currentResults.length === 0) return;
    let nextIdx;
    if (state.isShuffle) {
      nextIdx = Math.floor(Math.random() * state.currentResults.length);
    } else {
      nextIdx = (state.currentTrackIndex + 1) % state.currentResults.length;
    }
    loadTrackIntoPlayer(state.currentResults[nextIdx], nextIdx, state.isPlaying);
  }

  // Transport: Previous Track
  function handlePrevTrack() {
    if (state.currentResults.length === 0) return;
    const prevIdx = (state.currentTrackIndex - 1 + state.currentResults.length) % state.currentResults.length;
    loadTrackIntoPlayer(state.currentResults[prevIdx], prevIdx, state.isPlaying);
  }

  btnPlayerNext.addEventListener("click", handleNextTrack);
  btnPlayerPrev.addEventListener("click", handlePrevTrack);

  btnPlayerShuffle.addEventListener("click", () => {
    state.isShuffle = !state.isShuffle;
    btnPlayerShuffle.classList.toggle("active", state.isShuffle);
    showToast(state.isShuffle ? "Shuffle enabled" : "Shuffle disabled");
  });

  btnPlayerRepeat.addEventListener("click", () => {
    state.isRepeat = !state.isRepeat;
    btnPlayerRepeat.classList.toggle("active", state.isRepeat);
    showToast(state.isRepeat ? "Repeat enabled" : "Repeat disabled");
  });

  // --------------------------------------------------------------------------
  // Monochrome Waveform Visualizer (Canvas 1-Bit Graphics)
  // --------------------------------------------------------------------------
  let waveformAnimId = null;
  function startWaveformVisualizer() {
    if (!waveformCanvas) return;
    const ctx = waveformCanvas.getContext("2d");
    const numBars = 32;
    const barWidth = waveformCanvas.width / numBars;

    function draw() {
      ctx.fillStyle = "#FFFFFF";
      ctx.fillRect(0, 0, waveformCanvas.width, waveformCanvas.height);

      ctx.fillStyle = "#000000";
      for (let i = 0; i < numBars; i++) {
        // Pseudo-random audio wave pattern with oscillation
        const t = Date.now() * 0.005 + i * 0.3;
        const amplitude = (Math.sin(t) * 0.4 + 0.5) * (Math.random() * 0.3 + 0.7);
        const barHeight = Math.max(3, amplitude * (waveformCanvas.height - 10));
        const x = i * barWidth + 2;
        const y = (waveformCanvas.height - barHeight) / 2;

        ctx.fillRect(x, y, barWidth - 4, barHeight);
      }

      waveformAnimId = requestAnimationFrame(draw);
    }
    draw();
  }

  function stopWaveformVisualizer() {
    if (waveformAnimId) {
      cancelAnimationFrame(waveformAnimId);
      waveformAnimId = null;
    }
    if (waveformCanvas) {
      const ctx = waveformCanvas.getContext("2d");
      ctx.fillStyle = "#FFFFFF";
      ctx.fillRect(0, 0, waveformCanvas.width, waveformCanvas.height);
      // Flat center baseline in idle
      ctx.fillStyle = "#000000";
      ctx.fillRect(0, waveformCanvas.height / 2 - 1, waveformCanvas.width, 2);
    }
  }

  // Draw initial idle waveform baseline
  stopWaveformVisualizer();

  // --------------------------------------------------------------------------
  // Sorting & Filtering Client-Side in Box 3
  // --------------------------------------------------------------------------
  sortResultsSelect.addEventListener("change", applyClientFiltersAndSort);
  filterMinScoreSelect.addEventListener("change", applyClientFiltersAndSort);

  function applyClientFiltersAndSort() {
    const sortBy = sortResultsSelect.value;
    const minScore = parseFloat(filterMinScoreSelect.value) || 0;
    const cards = Array.from(resultsContainer.querySelectorAll(".track-card"));

    cards.forEach(card => {
      const score = parseFloat(card.dataset.score) || 0;
      card.classList.toggle("hidden", score < minScore);
    });

    cards.sort((a, b) => {
      switch (sortBy) {
        case "score_desc": return parseFloat(b.dataset.score) - parseFloat(a.dataset.score);
        case "artist_asc": return a.dataset.artist.localeCompare(b.dataset.artist);
        case "duration_desc": return parseFloat(b.dataset.duration) - parseFloat(a.dataset.duration);
        case "dance_desc": return parseFloat(b.dataset.dance) - parseFloat(a.dataset.dance);
        case "valence_desc": return parseFloat(b.dataset.valence) - parseFloat(a.dataset.valence);
        case "rank":
        default: return parseInt(a.dataset.rank, 10) - parseInt(b.dataset.rank, 10);
      }
    });

    cards.forEach(card => resultsContainer.appendChild(card));
  }

  // --------------------------------------------------------------------------
  // Favorites Persistence
  // --------------------------------------------------------------------------
  function isTrackFavorited(id) {
    return state.favorites.some(f => (f.spotify_track_id || f.track_label) === id);
  }

  function toggleFavorite(track, buttonEl) {
    const id = track.spotify_track_id || track.track_label;
    const existingIdx = state.favorites.findIndex(f => (f.spotify_track_id || f.track_label) === id);

    if (existingIdx >= 0) {
      state.favorites.splice(existingIdx, 1);
      buttonEl.classList.remove("active");
      showToast(`Removed from favorites.`);
    } else {
      state.favorites.push(track);
      buttonEl.classList.add("active");
      showToast(`Saved to favorites.`);
    }

    localStorage.setItem("mono_favorites", JSON.stringify(state.favorites));
    updateFavoritesBadge();
    renderFavorites();
  }

  function updateFavoritesBadge() {
    favoritesCountBadge.textContent = state.favorites.length;
  }

  function renderFavorites() {
    if (state.favorites.length === 0) {
      favoritesContainer.innerHTML = "";
      const empty = document.getElementById("favorites-empty-state");
      if (empty) favoritesContainer.appendChild(empty);
      return;
    }

    favoritesContainer.innerHTML = "";
    state.favorites.forEach((fav, idx) => {
      const item = document.createElement("div");
      item.className = "favorite-item-card";
      item.innerHTML = `
        <div class="fav-info">
          <div class="fav-artist">${escapeHtml(fav.artist)} &mdash; ${escapeHtml(fav.track_label)}</div>
          <div class="fav-meta">
            ${escapeHtml(fav.genres_display)} | ${fav.duration_display} | Score: ${fav.match_score}%
          </div>
        </div>
        <div class="fav-actions">
          <button type="button" class="btn btn-secondary btn-xs btn-play-fav">PLAY</button>
          <button type="button" class="btn btn-secondary btn-xs btn-remove-fav" data-id="${fav.spotify_track_id || fav.track_label}">REMOVE</button>
        </div>
      `;

      item.querySelector(".btn-play-fav").addEventListener("click", () => {
        loadTrackIntoPlayer(fav, idx, true);
        document.getElementById("box-player").scrollIntoView({ behavior: "smooth" });
      });

      item.querySelector(".btn-remove-fav").addEventListener("click", () => {
        const id = fav.spotify_track_id || fav.track_label;
        state.favorites = state.favorites.filter(f => (f.spotify_track_id || f.track_label) !== id);
        localStorage.setItem("mono_favorites", JSON.stringify(state.favorites));
        updateFavoritesBadge();
        renderFavorites();
        const card = document.querySelector(`.track-card[data-track-id='${id}']`);
        if (card) card.querySelector(".btn-favorite")?.classList.remove("active");
        showToast("Removed from favorites.");
      });

      favoritesContainer.appendChild(item);
    });
  }

  btnClearFavorites.addEventListener("click", () => {
    if (state.favorites.length === 0) return;
    if (confirm("Clear all favorites?")) {
      state.favorites = [];
      localStorage.removeItem("mono_favorites");
      updateFavoritesBadge();
      renderFavorites();
      document.querySelectorAll(".btn-favorite").forEach(b => b.classList.remove("active"));
      showToast("Favorites cleared.");
    }
  });

  btnExportFavorites.addEventListener("click", () => {
    if (state.favorites.length === 0) {
      showToast("No favorites to export.");
      return;
    }
    exportToCsv(state.favorites, "monomusic_favorites.csv");
  });

  btnExportResults.addEventListener("click", () => {
    if (state.currentResults.length === 0) return;
    exportToCsv(state.currentResults, "monomusic_recommendations.csv");
  });

  function exportToCsv(items, filename) {
    const headers = ["Rank", "Track Label", "Artist", "Genres", "Match Score (%)", "Duration", "Time Signature", "Spotify Track Id"];
    const rows = items.map(t => [
      t.rank || "",
      `"${t.track_label}"`,
      `"${t.artist.replace(/"/g, '""')}"`,
      `"${t.genres_display.replace(/"/g, '""')}"`,
      t.match_score,
      `"${t.duration_display}"`,
      t.time_signature,
      `"${t.spotify_track_id}"`
    ]);

    const csvContent = "data:text/csv;charset=utf-8," + [headers.join(","), ...rows.map(r => r.join(","))].join("\n");
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement("a");
    link.setAttribute("href", encodedUri);
    link.setAttribute("download", filename);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    showToast(`Exported ${filename}`);
  }

  function escapeHtml(str) {
    if (!str) return "";
    return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#039;");
  }

  // --------------------------------------------------------------------------
  // Initial Bootstrapping
  // --------------------------------------------------------------------------
  async function init() {
    updateFavoritesBadge();
    renderFavorites();

    try {
      const res = await fetch("/api/dataset-info");
      const data = await res.json();
      if (res.ok && data.status === "ready" && data.stats) {
        renderDatasetInfo(data.stats, data.is_sample_dataset);
      }
    } catch (e) {
      console.warn("Could not fetch dataset info:", e);
    }
  }

  init();
});
