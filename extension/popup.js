(() => {
  const state = {
    serverUrl: "http://localhost:8765",
    mediaType: "video",
    hasVideo: true,
    inSettings: false,
  };

  const els = {
    serverPill: document.getElementById("server-pill"),
    toggleSettingsBtn: document.getElementById("toggle-settings-btn"),
    screenMain: document.getElementById("screen-main"),
    screenSettings: document.getElementById("screen-settings"),

    modeThumb: document.getElementById("popup-mode-thumb"),
    modeVideo: document.getElementById("mode-video"),
    modeAudio: document.getElementById("mode-audio"),
    audioOnlyTag: document.getElementById("audio-only-tag"),
    tabUrl: document.getElementById("tab-url"),
    fetchInfoBtn: document.getElementById("fetch-info-btn"),
    previewBox: document.getElementById("preview-box"),
    previewThumb: document.getElementById("preview-thumb"),
    previewTitle: document.getElementById("preview-title"),
    previewSub: document.getElementById("preview-sub"),

    optionsTrack: document.getElementById("popup-options-track"),
    videoControls: document.getElementById("video-controls"),
    audioControls: document.getElementById("audio-controls"),
    videoQuality: document.getElementById("video-quality"),
    audioFormat: document.getElementById("audio-format"),
    audioBitrate: document.getElementById("audio-bitrate"),

    mainError: document.getElementById("main-error"),
    mainNote: document.getElementById("main-note"),
    downloadBtn: document.getElementById("download-btn"),
    progressPanel: document.getElementById("progress-panel"),
    progressLabel: document.getElementById("progress-label"),
    progressPct: document.getElementById("progress-pct"),
    progressFill: document.getElementById("progress-fill"),
    progressDetail: document.getElementById("progress-detail"),

    settingsForm: document.getElementById("settings-form"),
    serverUrlInput: document.getElementById("server-url"),
    settingsMsg: document.getElementById("settings-msg"),
    backMainBtn: document.getElementById("back-main-btn"),
  };

  function show(el) {
    el.classList.remove("hidden");
  }
  function hide(el) {
    el.classList.add("hidden");
  }
  function setAlert(el, msg, kind = "error") {
    if (!msg) {
      hide(el);
      el.textContent = "";
      return;
    }
    el.className = `alert alert-${kind}`;
    el.textContent = msg;
    show(el);
  }

  function switchScreen(toSettings) {
    state.inSettings = toSettings;
    if (toSettings) {
      hide(els.screenMain);
      show(els.screenSettings);
    } else {
      hide(els.screenSettings);
      show(els.screenMain);
    }
  }

  function createLiquidSpring(thumb) {
    let x = 0, w = 0, vx = 0, vw = 0, tx = 0, tw = 0, rafId = null, lastTs = 0, initialized = false;
    const stiffness = 145, damping = 15.5;

    function apply(stretchX = 1, squishY = 1, moving = false) {
      thumb.style.width = `${Math.max(0, w).toFixed(2)}px`;
      thumb.style.transform = `translate3d(${x.toFixed(2)}px, 0, 0) scale(${stretchX.toFixed(4)}, ${squishY.toFixed(4)})`;
      thumb.classList.toggle("is-gliding", moving);
    }

    function tick(ts) {
      const dt = Math.min(0.032, Math.max(0.004, (ts - lastTs) / 1000));
      lastTs = ts;
      vx += ((tx - x) * stiffness - vx * damping) * dt;
      vw += ((tw - w) * stiffness - vw * damping) * dt;
      x += vx * dt;
      w += vw * dt;
      const sr = Math.min(0.18, Math.abs(vx) * 0.00045);
      if (Math.abs(tx - x) < 0.12 && Math.abs(vx) < 0.4 && Math.abs(tw - w) < 0.12 && Math.abs(vw) < 0.4) {
        x = tx; w = tw; vx = 0; vw = 0; apply(1, 1, false); rafId = null; return;
      }
      apply(1 + sr, 1 - sr * 0.25, true);
      rafId = requestAnimationFrame(tick);
    }

    return function moveTo(btn, instant = false) {
      if (!thumb || !btn || btn.offsetWidth === 0) return;
      tx = btn.offsetLeft; tw = btn.offsetWidth;
      if (!initialized || instant) {
        if (rafId) cancelAnimationFrame(rafId);
        rafId = null; x = tx; w = tw; vx = 0; vw = 0; initialized = true;
        apply(1, 1); return;
      }
      if (!rafId) { lastTs = performance.now(); rafId = requestAnimationFrame(tick); }
    };
  }

  const movePopupThumb = createLiquidSpring(els.modeThumb);

  function syncPopupModeThumb(instant = false) {
    const active = state.hasVideo ? state.mediaType : "audio";
    const btn = active === "video" ? els.modeVideo : els.modeAudio;
    movePopupThumb(btn, instant);
  }

  function applyMediaTypeUI(instant = false) {
    const active = state.hasVideo ? state.mediaType : "audio";
    if (!state.hasVideo) {
      hide(els.modeVideo);
      show(els.audioOnlyTag);
    } else {
      show(els.modeVideo);
      hide(els.audioOnlyTag);
    }

    if (active === "video") {
      els.modeVideo.classList.add("active");
      els.modeAudio.classList.remove("active");
      els.optionsTrack.classList.remove("is-audio");
      els.videoControls.removeAttribute("inert");
      els.audioControls.setAttribute("inert", "");
    } else {
      els.modeAudio.classList.add("active");
      els.modeVideo.classList.remove("active");
      els.optionsTrack.classList.add("is-audio");
      els.audioControls.removeAttribute("inert");
      els.videoControls.setAttribute("inert", "");
    }
    syncPopupModeThumb(instant);
  }

  async function savePrefs() {
    await browser.storage.local.set({
      prefs: {
        type: state.mediaType,
        quality: els.videoQuality.value,
        audio_format: els.audioFormat.value,
        bitrate: Number(els.audioBitrate.value),
      },
    });
  }

  async function api(path, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (options.json !== undefined) {
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(options.json);
    }
    const resp = await fetch(`${state.serverUrl}${path}`, { ...options, headers });
    const text = await resp.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = { detail: text };
    }
    if (!resp.ok) {
      throw new Error(data.detail || `Server error (${resp.status})`);
    }
    return data;
  }

  function renderJob(job) {
    if (!job) return;
    show(els.progressPanel);
    const pct = Math.round(job.progress || 0);
    els.progressPct.textContent = `${pct}%`;
    els.progressFill.style.width = `${pct}%`;

    if (job.quality_note) {
      setAlert(els.mainNote, job.quality_note, "warn");
    }

    if (job.status === "queued") {
      const q = job.queue_position ? ` (#${job.queue_position})` : "";
      els.progressLabel.textContent = `Queued${q}`;
      els.progressDetail.textContent = "Waiting for worker slot...";
      els.downloadBtn.disabled = true;
    } else if (job.status === "downloading") {
      els.progressLabel.textContent = "Downloading...";
      els.progressDetail.textContent = job.title || "";
      els.downloadBtn.disabled = true;
    } else if (job.status === "processing") {
      els.progressLabel.textContent = "Processing with ffmpeg...";
      els.progressDetail.textContent = job.title || "";
      els.downloadBtn.disabled = true;
    } else if (job.status === "completed") {
      els.progressLabel.textContent = "Saved to Downloads";
      els.progressDetail.textContent = job.filename || "";
      els.downloadBtn.disabled = false;
    } else if (job.status === "failed") {
      els.progressLabel.textContent = "Failed";
      els.progressDetail.textContent = "";
      setAlert(els.mainError, job.error || "Download failed.");
      els.downloadBtn.disabled = false;
    }
  }

  async function fetchCurrentInfo() {
    const url = els.tabUrl.value.trim();
    if (!url || !/^https?:\/\//i.test(url)) {
      setAlert(els.mainError, "Enter a valid http/https URL.");
      return;
    }
    setAlert(els.mainError, "");
    setAlert(els.mainNote, "");
    els.fetchInfoBtn.disabled = true;
    els.fetchInfoBtn.textContent = "...";
    try {
      const info = await api("/api/info", { method: "POST", json: { url } });
      state.hasVideo = Boolean(info.has_video);
      applyMediaTypeUI();
      const formats = info.video_formats || [];
      Array.from(els.videoQuality.options).forEach((opt) => {
        const match = formats.find((f) => f.value === opt.value);
        if (!match) {
          opt.disabled = false;
          return;
        }
        opt.disabled = !match.available;
        opt.textContent = match.available ? match.label : `${match.label} (unavailable)`;
      });
      if (formats.length && state.hasVideo) {
        const cur = formats.find((f) => f.value === els.videoQuality.value);
        if (cur && !cur.available) {
          const prev = els.videoQuality.value;
          const avail = formats.filter((f) => f.available);
          const fallback = avail.find((f) => f.value !== "best") || avail[0];
          if (fallback) {
            els.videoQuality.value = fallback.value;
            setAlert(els.mainNote, `${prev} not available — switched to ${fallback.value}.`, "warn");
          }
        }
      }
      if (info.thumbnail) {
        els.previewThumb.src = info.thumbnail;
        show(els.previewThumb);
      } else {
        hide(els.previewThumb);
      }
      els.previewTitle.textContent = info.title || "Untitled";
      els.previewSub.textContent = [info.extractor, info.duration_text].filter(Boolean).join(" • ");
      show(els.previewBox);
      if (!info.has_video) {
        setAlert(els.mainNote, "Audio-only source — Video option hidden.", "warn");
      }
    } catch (err) {
      setAlert(els.mainError, err.message);
    } finally {
      els.fetchInfoBtn.disabled = false;
      els.fetchInfoBtn.textContent = "Fetch";
    }
  }

  async function init() {
    const stored = await browser.storage.local.get([
      "serverUrl",
      "prefs",
      "activeJob",
    ]);

    state.serverUrl = (stored.serverUrl || "http://localhost:8765").replace(/\/+$/, "");
    els.serverUrlInput.value = state.serverUrl;
    els.serverPill.textContent = state.serverUrl;

    if (stored.prefs) {
      if (stored.prefs.type === "audio" || stored.prefs.type === "video") {
        state.mediaType = stored.prefs.type;
      }
      if (stored.prefs.quality) els.videoQuality.value = stored.prefs.quality;
      if (stored.prefs.audio_format) els.audioFormat.value = stored.prefs.audio_format;
      if (stored.prefs.bitrate) els.audioBitrate.value = String(stored.prefs.bitrate);
    }
    applyMediaTypeUI(true);
    switchScreen(false);

    try {
      const tabs = await browser.tabs.query({ active: true, currentWindow: true });
      const currentUrl = tabs[0]?.url || "";
      if (/^https?:\/\//i.test(currentUrl)) {
        els.tabUrl.value = currentUrl;
        fetchCurrentInfo();
      }
    } catch {
      // ignore tab read error
    }

    if (stored.activeJob && Date.now() - (stored.activeJob.updated_at || 0) < 300000) {
      renderJob(stored.activeJob);
    }
  }

  browser.storage.onChanged.addListener((changes, area) => {
    if (area === "local" && changes.activeJob?.newValue) {
      renderJob(changes.activeJob.newValue);
    }
  });

  els.toggleSettingsBtn.addEventListener("click", () => {
    switchScreen(!state.inSettings);
  });

  els.backMainBtn.addEventListener("click", () => switchScreen(false));

  [els.modeVideo, els.modeAudio].forEach((btn) => {
    btn.addEventListener("click", () => {
      state.mediaType = btn.dataset.type;
      applyMediaTypeUI();
      savePrefs();
    });
  });

  [els.videoQuality, els.audioFormat, els.audioBitrate].forEach((sel) => {
    sel.addEventListener("change", savePrefs);
  });

  els.fetchInfoBtn.addEventListener("click", fetchCurrentInfo);

  els.downloadBtn.addEventListener("click", async () => {
    const url = els.tabUrl.value.trim();
    if (!url || !/^https?:\/\//i.test(url)) {
      setAlert(els.mainError, "Enter a valid http/https URL.");
      return;
    }
    setAlert(els.mainError, "");
    setAlert(els.mainNote, "");
    els.downloadBtn.disabled = true;

    const payload = {
      url,
      type: state.hasVideo ? state.mediaType : "audio",
      quality: els.videoQuality.value,
      audio_format: els.audioFormat.value,
      bitrate: Number(els.audioBitrate.value),
    };

    const res = await browser.runtime.sendMessage({
      action: "startDownload",
      payload,
    });
    if (!res?.ok) {
      setAlert(els.mainError, res?.error || "Could not start download.");
      els.downloadBtn.disabled = false;
    }
  });

  els.settingsForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    setAlert(els.settingsMsg, "");
    const serverUrl = els.serverUrlInput.value.trim().replace(/\/+$/, "");
    try {
      const resp = await fetch(`${serverUrl}/health`);
      if (!resp.ok) {
        throw new Error(`Server returned status ${resp.status}`);
      }
      state.serverUrl = serverUrl;
      await browser.storage.local.set({ serverUrl });
      els.serverPill.textContent = serverUrl;
      setAlert(els.settingsMsg, "Server connected!", "success");
      setTimeout(() => switchScreen(false), 500);
    } catch (err) {
      setAlert(els.settingsMsg, `Could not reach server: ${err.message}`, "error");
    }
  });

  init();
})();
