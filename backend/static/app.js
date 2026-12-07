(() => {
  const STORAGE_PREFS = "GrabIt_prefs";
  const STORAGE_HISTORY = "GrabIt_history";

  const state = {
    currentView: "home",
    mediaType: "video",
    quality: "best",
    audioFormat: "mp3",
    bitrate: 192,
    hasVideo: true,
    pollTimer: null,
    lastBlobUrl: null,
    lastFilename: null,
    inspectDebounce: null,
  };

  const els = {
    navBtns: document.querySelectorAll(".nav-btn"),
    navThumb: document.getElementById("nav-thumb"),
    historyCount: document.getElementById("history-count"),

    pagesViewport: document.getElementById("pages-viewport"),
    pagesTrack: document.getElementById("pages-track"),
    viewHome: document.getElementById("view-home"),
    viewHistory: document.getElementById("view-history"),

    modeThumb: document.getElementById("mode-thumb"),
    modeVideoBtn: document.getElementById("mode-video-btn"),
    modeAudioBtn: document.getElementById("mode-audio-btn"),
    audioOnlyBadge: document.getElementById("audio-only-badge"),
    videoOptions: document.getElementById("video-options"),
    audioOptions: document.getElementById("audio-options"),
    optionsViewport: document.getElementById("options-viewport"),
    optionsTrack: document.getElementById("options-track"),
    qualityHint: document.getElementById("quality-hint"),
    qualityThumb: document.getElementById("quality-thumb"),
    formatThumb: document.getElementById("format-thumb"),
    bitrateThumb: document.getElementById("bitrate-thumb"),
    qualityPills: document.querySelectorAll("#video-quality-pills .q-tile"),
    formatPills: document.querySelectorAll("#audio-format-pills .q-tile"),
    bitratePills: document.querySelectorAll("#audio-bitrate-pills .q-tile"),

    downloadForm: document.getElementById("download-form"),
    mediaUrl: document.getElementById("media-url"),
    pasteBtn: document.getElementById("paste-btn"),
    fetchBtn: document.getElementById("fetch-btn"),
    downloadBtn: document.getElementById("download-btn"),
    downloadBtnLabel: document.getElementById("download-btn-label"),
    homeError: document.getElementById("home-error"),
    homeNote: document.getElementById("home-note"),

    previewEmpty: document.getElementById("preview-empty"),
    mediaPreview: document.getElementById("media-preview"),
    clearPreviewBtn: document.getElementById("clear-preview-btn"),
    previewThumb: document.getElementById("preview-thumb"),
    previewTitle: document.getElementById("preview-title"),
    previewUploader: document.getElementById("preview-uploader"),
    previewExtractor: document.getElementById("preview-extractor"),
    previewDuration: document.getElementById("preview-duration"),
    previewMaxRes: document.getElementById("preview-max-res"),

    progressBox: document.getElementById("progress-box"),
    progressDot: document.getElementById("progress-dot"),
    progressStatus: document.getElementById("progress-status"),
    progressPct: document.getElementById("progress-pct"),
    progressFill: document.getElementById("progress-fill"),
    progressSub: document.getElementById("progress-sub"),
    progressQualityNote: document.getElementById("progress-quality-note"),
    manualSaveBtn: document.getElementById("manual-save-btn"),

    quickHistoryList: document.getElementById("quick-history-list"),
    openFullHistory: document.getElementById("open-full-history"),

    historyList: document.getElementById("history-list"),
    historyError: document.getElementById("history-error"),
    refreshHistoryBtn: document.getElementById("refresh-history-btn"),
    clearHistoryBtn: document.getElementById("clear-history-btn"),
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
    el.className = `alert-box alert-${kind}`;
    el.textContent = msg;
    show(el);
  }

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  function createLiquidSpring(thumb) {
    let x = 0;
    let y = 0;
    let w = 0;
    let h = 0;
    let vx = 0;
    let vy = 0;
    let vw = 0;
    let vh = 0;
    let tx = 0;
    let ty = 0;
    let tw = 0;
    let th = 0;
    let rafId = null;
    let lastTs = 0;
    let initialized = false;

    const stiffness = 145;
    const damping = 15.5;

    function apply(stretchX = 1, squishY = 1, moving = false) {
      thumb.style.width = `${Math.max(0, w).toFixed(2)}px`;
      thumb.style.height = `${Math.max(0, h).toFixed(2)}px`;
      thumb.style.transform = `translate3d(${x.toFixed(2)}px, ${y.toFixed(2)}px, 0) scale(${stretchX.toFixed(4)}, ${squishY.toFixed(4)})`;
      thumb.classList.toggle("is-gliding", moving);
    }

    function tick(ts) {
      const dt = Math.min(0.032, Math.max(0.004, (ts - lastTs) / 1000));
      lastTs = ts;

      vx += ((tx - x) * stiffness - vx * damping) * dt;
      vy += ((ty - y) * stiffness - vy * damping) * dt;
      vw += ((tw - w) * stiffness - vw * damping) * dt;
      vh += ((th - h) * stiffness - vh * damping) * dt;

      x += vx * dt;
      y += vy * dt;
      w += vw * dt;
      h += vh * dt;

      const speedRatio = Math.min(0.18, Math.abs(vx) * 0.00045);
      const stretchX = 1 + speedRatio;
      const squishY = 1 - speedRatio * 0.25;

      const settled =
        Math.abs(tx - x) < 0.12 &&
        Math.abs(vx) < 0.4 &&
        Math.abs(ty - y) < 0.12 &&
        Math.abs(vy) < 0.4 &&
        Math.abs(tw - w) < 0.12 &&
        Math.abs(vw) < 0.4 &&
        Math.abs(th - h) < 0.12 &&
        Math.abs(vh) < 0.4;

      if (settled) {
        x = tx;
        y = ty;
        w = tw;
        h = th;
        vx = 0;
        vy = 0;
        vw = 0;
        vh = 0;
        apply(1, 1, false);
        rafId = null;
        return;
      }

      apply(stretchX, squishY, true);
      rafId = requestAnimationFrame(tick);
    }

    return function moveTo(btn, instant = false) {
      if (!thumb || !btn || btn.offsetWidth === 0 || btn.offsetHeight === 0) return;
      tx = btn.offsetLeft;
      ty = btn.offsetTop;
      tw = btn.offsetWidth;
      th = btn.offsetHeight;
      if (!initialized || instant) {
        if (rafId) cancelAnimationFrame(rafId);
        rafId = null;
        x = tx;
        y = ty;
        w = tw;
        h = th;
        vx = 0;
        vy = 0;
        vw = 0;
        vh = 0;
        initialized = true;
        apply(1, 1, false);
        return;
      }
      if (!rafId) {
        lastTs = performance.now();
        rafId = requestAnimationFrame(tick);
      }
    };
  }

  const moveNavThumb = createLiquidSpring(els.navThumb);
  const moveModeThumb = createLiquidSpring(els.modeThumb);
  const moveQualityThumb = createLiquidSpring(els.qualityThumb);
  const moveFormatThumb = createLiquidSpring(els.formatThumb);
  const moveBitrateThumb = createLiquidSpring(els.bitrateThumb);

  function syncNavThumb(instant = false) {
    const activeNav = document.querySelector("#main-nav .nav-btn.active");
    moveNavThumb(activeNav, instant);
  }

  function syncModeThumb(instant = false) {
    const type = state.hasVideo ? state.mediaType : "audio";
    const activeMode = type === "video" ? els.modeVideoBtn : els.modeAudioBtn;
    moveModeThumb(activeMode, instant);
  }

  function syncQualityThumb(instant = false) {
    const active = document.querySelector("#video-quality-pills .q-tile.active");
    moveQualityThumb(active, instant);
  }

  function syncAudioThumbs(instant = false) {
    const activeFmt = document.querySelector("#audio-format-pills .q-tile.active");
    const activeBit = document.querySelector("#audio-bitrate-pills .q-tile.active");
    moveFormatThumb(activeFmt, instant);
    moveBitrateThumb(activeBit, instant);
  }

  function syncAllThumbs(instant = false) {
    syncNavThumb(instant);
    syncModeThumb(instant);
    syncQualityThumb(instant);
    syncAudioThumbs(instant);
  }

  function loadPrefs() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_PREFS) || "{}");
      if (saved.type === "audio" || saved.type === "video") {
        state.mediaType = saved.type;
      }
      if (saved.quality) state.quality = saved.quality;
      if (saved.audio_format) state.audioFormat = saved.audio_format;
      if (saved.bitrate) state.bitrate = Number(saved.bitrate);
    } catch {
      // ignore malformed storage
    }
    syncOptionPills(true);
    applyMediaTypeUI(true);
    renderQuickHistory();
    syncNavThumb(true);
  }

  function savePrefs() {
    localStorage.setItem(
      STORAGE_PREFS,
      JSON.stringify({
        type: state.mediaType,
        quality: state.quality,
        audio_format: state.audioFormat,
        bitrate: state.bitrate,
      })
    );
  }

  function syncOptionPills(instant = false) {
    els.qualityPills.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.quality === state.quality);
    });
    els.formatPills.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.format === state.audioFormat);
    });
    els.bitratePills.forEach((btn) => {
      btn.classList.toggle("active", Number(btn.dataset.bitrate) === state.bitrate);
    });
    updateCtaLabel();
    syncQualityThumb(instant);
    syncAudioThumbs(instant);
  }

  let lastModeRendered = null;

  function updateCtaLabel(direction = null) {
    const active = state.hasVideo ? state.mediaType : "audio";
    const nextText =
      active === "video"
        ? `Download ${state.quality === "best" ? "Best MP4" : `${state.quality} MP4`}`
        : `Extract ${state.audioFormat.toUpperCase()} · ${state.bitrate}k`;

    if (els.downloadBtnLabel.textContent !== nextText) {
      els.downloadBtnLabel.textContent = nextText;
      if (direction) {
        els.downloadBtnLabel.classList.remove("slide-from-right", "slide-from-left");
        els.downloadBtnLabel.getBoundingClientRect();
        els.downloadBtnLabel.classList.add(
          direction === "audio" ? "slide-from-right" : "slide-from-left"
        );
      }
    }
  }

  function syncOptionsHeight(activePanel, instant = false) {
    if (!els.optionsViewport || !activePanel) return;
    const targetH = activePanel.offsetHeight;
    if (targetH <= 0) return;
    if (instant) {
      els.optionsViewport.classList.add("no-anim");
      els.optionsTrack.classList.add("no-anim");
    }
    els.optionsViewport.style.height = `${targetH}px`;
    if (instant) {
      els.optionsViewport.getBoundingClientRect();
      requestAnimationFrame(() => {
        els.optionsViewport.classList.remove("no-anim");
        els.optionsTrack.classList.remove("no-anim");
      });
    }
  }

  function applyMediaTypeUI(instant = false) {
    const type = state.hasVideo ? state.mediaType : "audio";
    const changed = lastModeRendered !== null && lastModeRendered !== type;
    lastModeRendered = type;

    if (!state.hasVideo) {
      hide(els.modeVideoBtn);
      show(els.audioOnlyBadge);
    } else {
      show(els.modeVideoBtn);
      hide(els.audioOnlyBadge);
    }

    if (type === "video") {
      els.modeVideoBtn.classList.add("active");
      els.modeAudioBtn.classList.remove("active");
      els.optionsTrack.classList.remove("is-audio");
      els.videoOptions.removeAttribute("inert");
      els.audioOptions.setAttribute("inert", "");
      syncOptionsHeight(els.videoOptions, instant);
    } else {
      els.modeAudioBtn.classList.add("active");
      els.modeVideoBtn.classList.remove("active");
      els.optionsTrack.classList.add("is-audio");
      els.audioOptions.removeAttribute("inert");
      els.videoOptions.setAttribute("inert", "");
      syncOptionsHeight(els.audioOptions, instant);
    }
    updateCtaLabel(changed && !instant ? type : null);
    syncModeThumb(instant);
    syncQualityThumb(true);
    syncAudioThumbs(true);
  }

  async function api(path, options = {}) {
    const headers = new Headers(options.headers || {});
    if (options.json !== undefined) {
      headers.set("Content-Type", "application/json");
      options.body = JSON.stringify(options.json);
    }
    const resp = await fetch(path, { ...options, headers });
    const text = await resp.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = { detail: text };
    }
    if (!resp.ok) {
      throw new Error(data.detail || `Request failed (${resp.status})`);
    }
    return data;
  }

  function syncPagesHeight(activePage, instant = false) {
    if (!els.pagesViewport || !activePage) return;
    const targetH = activePage.offsetHeight;
    if (targetH <= 0) return;
    if (instant) {
      els.pagesViewport.classList.add("no-anim");
      els.pagesTrack.classList.add("no-anim");
    }
    els.pagesViewport.style.height = `${targetH}px`;
    if (instant) {
      els.pagesViewport.getBoundingClientRect();
      requestAnimationFrame(() => {
        els.pagesViewport.classList.remove("no-anim");
        els.pagesTrack.classList.remove("no-anim");
      });
    }
  }

  function switchView(name) {
    state.currentView = name;
    els.navBtns.forEach((b) => b.classList.toggle("active", b.dataset.view === name));
    syncNavThumb();

    if (name === "home") {
      els.pagesTrack.classList.remove("is-history");
      els.viewHome.removeAttribute("inert");
      els.viewHistory.setAttribute("inert", "");
      renderQuickHistory();
      const activeType = state.hasVideo ? state.mediaType : "audio";
      syncOptionsHeight(activeType === "video" ? els.videoOptions : els.audioOptions, true);
      syncModeThumb(true);
      syncQualityThumb(true);
      syncAudioThumbs(true);
      syncPagesHeight(els.viewHome);
    }
    if (name === "history") {
      els.pagesTrack.classList.add("is-history");
      els.viewHistory.removeAttribute("inert");
      els.viewHome.setAttribute("inert", "");
      loadHistory().then(() => {
        if (state.currentView === "history") {
          syncPagesHeight(els.viewHistory);
        }
      });
      syncPagesHeight(els.viewHistory);
    }
  }

  els.navBtns.forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  els.openFullHistory.addEventListener("click", () => switchView("history"));

  [els.modeVideoBtn, els.modeAudioBtn].forEach((btn) => {
    btn.addEventListener("click", () => {
      state.mediaType = btn.dataset.type;
      savePrefs();
      applyMediaTypeUI();
    });
  });

  els.qualityPills.forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.disabled) return;
      state.quality = btn.dataset.quality;
      syncOptionPills();
      savePrefs();
    });
  });

  els.formatPills.forEach((btn) => {
    btn.addEventListener("click", () => {
      state.audioFormat = btn.dataset.format;
      syncOptionPills();
      savePrefs();
    });
  });

  els.bitratePills.forEach((btn) => {
    btn.addEventListener("click", () => {
      state.bitrate = Number(btn.dataset.bitrate);
      syncOptionPills();
      savePrefs();
    });
  });

  function resetPreview() {
    state.hasVideo = true;
    els.qualityPills.forEach((b) => {
      b.disabled = false;
      b.removeAttribute("aria-disabled");
      b.classList.remove("dimmed");
      b.title = "";
    });
    els.qualityHint.textContent = "Best available MP4";
    applyMediaTypeUI();
    hide(els.mediaPreview);
    hide(els.clearPreviewBtn);
    show(els.previewEmpty);
    setAlert(els.homeNote, "");
  }

  els.clearPreviewBtn.addEventListener("click", () => {
    els.mediaUrl.value = "";
    resetPreview();
  });

  els.mediaUrl.addEventListener("input", () => {
    if (!els.mediaUrl.value.trim()) {
      resetPreview();
    }
  });

  els.mediaUrl.addEventListener("paste", () => {
    clearTimeout(state.inspectDebounce);
    state.inspectDebounce = setTimeout(() => {
      const val = els.mediaUrl.value.trim();
      if (/^https?:\/\//i.test(val)) {
        fetchInfo();
      }
    }, 120);
  });

  els.pasteBtn.addEventListener("click", async () => {
    try {
      const text = (await navigator.clipboard.readText()).trim();
      if (text) {
        els.mediaUrl.value = text;
        if (/^https?:\/\//i.test(text)) {
          fetchInfo();
        }
      }
    } catch {
      els.mediaUrl.focus();
      setAlert(els.homeNote, "Clipboard permission denied — press Ctrl+V inside the input box.", "accent");
    }
  });

  function updateQualityPillsFromInfo(info) {
    const formats = info.video_formats || [];
    els.qualityPills.forEach((btn) => {
      const match = formats.find((f) => f.value === btn.dataset.quality);
      if (!match) {
        btn.disabled = false;
        btn.removeAttribute("aria-disabled");
        btn.classList.remove("dimmed");
        btn.title = "";
        return;
      }
      const isAvailable = Boolean(match.available);
      btn.disabled = !isAvailable;
      btn.setAttribute("aria-disabled", String(!isAvailable));
      btn.classList.toggle("dimmed", !isAvailable);
      btn.title = isAvailable ? match.label : `${match.label} is not available for this source`;
    });

    if (formats.length && state.hasVideo) {
      const currentMatch = formats.find((f) => f.value === state.quality);
      if (currentMatch && !currentMatch.available) {
        const previousQuality = state.quality;
        const available = formats.filter((f) => f.available);
        const fallback = available.find((f) => f.value !== "best") || available[0];
        if (fallback) {
          state.quality = fallback.value;
          syncOptionPills();
          setAlert(
            els.homeNote,
            `${previousQuality} is not available for this video — selected ${fallback.value === "best" ? "Best" : fallback.value} instead.`,
            "accent"
          );
        }
      }
    }

    if (info.max_height) {
      els.qualityHint.textContent = `Source max ${info.max_height}p`;
      els.previewMaxRes.textContent = `MAX ${info.max_height}P`;
      show(els.previewMaxRes);
    } else {
      els.qualityHint.textContent = "Best available MP4";
      hide(els.previewMaxRes);
    }
  }

  async function fetchInfo() {
    const url = els.mediaUrl.value.trim();
    if (!url) {
      setAlert(els.homeError, "Paste a video or audio URL first.");
      return;
    }
    setAlert(els.homeError, "");
    setAlert(els.homeNote, "");
    els.fetchBtn.disabled = true;
    els.fetchBtn.textContent = "Loading...";
    try {
      const info = await api("/api/info", { method: "POST", json: { url } });
      state.hasVideo = Boolean(info.has_video);
      applyMediaTypeUI();
      updateQualityPillsFromInfo(info);

      els.previewTitle.textContent = info.title || "Untitled";
      els.previewUploader.textContent = info.uploader ? info.uploader : "";
      els.previewExtractor.textContent = (info.extractor || "Media").toUpperCase();
      els.previewDuration.textContent = info.duration_text || "—";
      if (info.thumbnail) {
        els.previewThumb.src = info.thumbnail;
        show(els.previewThumb.parentElement);
      } else {
        hide(els.previewThumb.parentElement);
      }
      hide(els.previewEmpty);
      show(els.mediaPreview);
      show(els.clearPreviewBtn);

      if (!info.has_video) {
        setAlert(els.homeNote, "Audio-only source detected — Video mode has been hidden.", "accent");
      }
    } catch (err) {
      setAlert(els.homeError, err.message);
    } finally {
      els.fetchBtn.disabled = false;
      els.fetchBtn.textContent = "Preview";
    }
  }

  els.fetchBtn.addEventListener("click", fetchInfo);

  async function triggerBrowserFileDownload(jobId, fallbackName) {
    const resp = await fetch(`/api/file/${encodeURIComponent(jobId)}`);
    if (!resp.ok) {
      const txt = await resp.text();
      let detail = `Failed to download file (${resp.status})`;
      try {
        detail = JSON.parse(txt).detail || detail;
      } catch {}
      throw new Error(detail);
    }
    const blob = await resp.blob();
    if (state.lastBlobUrl) URL.revokeObjectURL(state.lastBlobUrl);
    const blobUrl = URL.createObjectURL(blob);
    state.lastBlobUrl = blobUrl;
    state.lastFilename = fallbackName || "download";

    const a = document.createElement("a");
    a.href = blobUrl;
    a.download = state.lastFilename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    show(els.manualSaveBtn);
  }

  els.manualSaveBtn.addEventListener("click", () => {
    if (!state.lastBlobUrl) return;
    const a = document.createElement("a");
    a.href = state.lastBlobUrl;
    a.download = state.lastFilename || "download";
    document.body.appendChild(a);
    a.click();
    a.remove();
  });

  els.downloadForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const url = els.mediaUrl.value.trim();
    if (!url) return;

    setAlert(els.homeError, "");
    setAlert(els.progressQualityNote, "");
    hide(els.manualSaveBtn);

    const activeType = state.hasVideo ? state.mediaType : "audio";
    const payload = {
      url,
      type: activeType,
      quality: state.quality,
      audio_format: state.audioFormat,
      bitrate: state.bitrate,
    };

    els.downloadBtn.disabled = true;
    show(els.progressBox);
    els.progressDot.style.background = "var(--emerald-mid)";
    els.progressStatus.textContent = "Preparing download...";
    els.progressPct.textContent = "0%";
    els.progressFill.style.width = "0%";
    els.progressSub.textContent = "";

    try {
      const start = await api("/api/download", { method: "POST", json: payload });
      const jobId = start.job_id;
      if (state.pollTimer) clearInterval(state.pollTimer);

      const poll = async () => {
        try {
          const p = await api(`/api/progress/${encodeURIComponent(jobId)}`);
          const pct = Math.round(p.progress || 0);
          els.progressPct.textContent = `${pct}%`;
          els.progressFill.style.width = `${pct}%`;

          if (p.quality_note) {
            setAlert(els.progressQualityNote, p.quality_note, "accent");
          }

          if (p.status === "queued") {
            const qPos = p.queue_position ? ` #${p.queue_position}` : "";
            els.progressDot.style.background = "#b45309";
            els.progressStatus.textContent = `Queued${qPos}`;
            els.progressSub.textContent = "Waiting for an open download slot";
          } else if (p.status === "downloading") {
            els.progressDot.style.background = "var(--emerald-mid)";
            els.progressStatus.textContent = p.title || "Downloading...";
            const parts = [p.quality];
            if (p.speed) parts.push(p.speed.trim());
            if (p.eta != null) parts.push(`ETA ${p.eta}s`);
            els.progressSub.textContent = parts.filter(Boolean).join(" · ");
          } else if (p.status === "processing") {
            els.progressDot.style.background = "var(--emerald-mid)";
            els.progressStatus.textContent = "Finalizing media file...";
            els.progressSub.textContent = p.title || "";
          } else if (p.status === "completed") {
            clearInterval(state.pollTimer);
            state.pollTimer = null;
            els.progressDot.style.background = "var(--ok)";
            els.progressStatus.textContent = "Saving to device...";
            els.progressPct.textContent = "100%";
            els.progressFill.style.width = "100%";
            els.progressSub.textContent = p.filename || "";
            saveLocalHistoryItem({
              job_id: jobId,
              url,
              title: p.title || p.filename || url,
              media_type: activeType,
              quality: p.quality || (activeType === "video" ? payload.quality : `${payload.audio_format.toUpperCase()} ${payload.bitrate}k`),
              status: "completed",
              created_at: new Date().toISOString(),
            });
            await triggerBrowserFileDownload(jobId, p.filename);
            els.progressStatus.textContent = "Saved to Downloads";
            els.downloadBtn.disabled = false;
          } else if (p.status === "failed") {
            clearInterval(state.pollTimer);
            state.pollTimer = null;
            els.progressDot.style.background = "var(--err)";
            saveLocalHistoryItem({
              job_id: jobId,
              url,
              title: p.title || url,
              media_type: activeType,
              quality: p.quality || (activeType === "video" ? payload.quality : `${payload.audio_format.toUpperCase()} ${payload.bitrate}k`),
              status: "failed",
              created_at: new Date().toISOString(),
            });
            els.progressStatus.textContent = "Failed";
            setAlert(els.homeError, p.error || "Download failed.");
            els.downloadBtn.disabled = false;
          }
        } catch (err) {
          clearInterval(state.pollTimer);
          state.pollTimer = null;
          els.progressDot.style.background = "var(--err)";
          setAlert(els.homeError, err.message);
          els.downloadBtn.disabled = false;
        }
      };

      await poll();
      if (state.pollTimer === null && els.downloadBtn.disabled) {
        state.pollTimer = setInterval(poll, 1000);
      }
    } catch (err) {
      setAlert(els.homeError, err.message);
      els.downloadBtn.disabled = false;
    }
  });

  function mediaTypeIcon(type) {
    if (type === "audio") {
      return `<div class="media-badge audio" title="Audio"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="2.75"/><circle cx="17.25" cy="16" r="2.75"/></svg></div>`;
    }
    return `<div class="media-badge video" title="Video"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="2.5" y="5.5" width="13.5" height="13" rx="2.5"/><path d="m16 10 5.5-3v10L16 14"/></svg></div>`;
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function getLocalHistory() {
    try {
      const items = JSON.parse(localStorage.getItem(STORAGE_HISTORY) || "[]");
      return Array.isArray(items) ? items : [];
    } catch {
      return [];
    }
  }

  function renderQuickHistory() {
    const items = getLocalHistory();
    if (items.length > 0) {
      els.historyCount.textContent = String(items.length);
      show(els.historyCount);
    } else {
      hide(els.historyCount);
    }
    syncNavThumb();

    const recent = items.slice(0, 4);
    if (!recent.length) {
      els.quickHistoryList.innerHTML = `<div class="quick-empty">Your recent downloads will appear here.</div>`;
      return;
    }

    els.quickHistoryList.innerHTML = recent
      .map(
        (item) => `
          <div class="quick-item">
            <div class="quick-item-left">
              ${mediaTypeIcon(item.media_type)}
              <div style="min-width:0;">
                <div class="quick-item-title" title="${escapeHtml(item.title)}">${escapeHtml(item.title)}</div>
                <div class="quick-item-sub mono">${escapeHtml(item.media_type.toUpperCase())} · ${escapeHtml(item.quality)}</div>
              </div>
            </div>
            <button class="soft-btn refill-quick-btn" type="button" data-url="${escapeHtml(item.url)}">Load</button>
          </div>
        `
      )
      .join("");

    els.quickHistoryList.querySelectorAll(".refill-quick-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        els.mediaUrl.value = btn.dataset.url;
        fetchInfo();
      });
    });
  }

  function saveLocalHistoryItem(entry) {
    const items = getLocalHistory().filter((item) => item.job_id !== entry.job_id);
    items.unshift(entry);
    localStorage.setItem(STORAGE_HISTORY, JSON.stringify(items.slice(0, 20)));
    renderQuickHistory();
  }

  async function loadHistory() {
    setAlert(els.historyError, "");
    try {
      const data = await api("/api/history");
      const items = data.storage === "local" ? getLocalHistory() : (data.items || []);
      if (!items.length) {
        els.historyList.innerHTML = `<div class="quick-empty">No downloads yet.</div>`;
        return;
      }
      els.historyList.innerHTML = items
        .map((item) => {
          const dt = new Date(item.created_at).toLocaleString();
          const dotClass = item.status === "completed" ? "ok" : item.status === "failed" ? "fail" : "";
          return `
            <div class="history-row">
              <div class="history-left">
                ${mediaTypeIcon(item.media_type)}
                <div style="min-width:0;">
                  <div class="history-title" title="${escapeHtml(item.title)}">${escapeHtml(item.title)}</div>
                  <div class="history-meta mono">
                    <span>${escapeHtml(item.media_type.toUpperCase())} · ${escapeHtml(item.quality)}</span>
                    <span>${escapeHtml(dt)}</span>
                  </div>
                </div>
              </div>
              <div class="history-right">
                <span class="state-indicator">
                  <span class="state-dot ${dotClass}"></span>
                  ${escapeHtml(item.status)}
                </span>
                <button class="soft-btn refill-btn" type="button" data-url="${escapeHtml(item.url)}">Load</button>
              </div>
            </div>
          `;
        })
        .join("");

      els.historyList.querySelectorAll(".refill-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          els.mediaUrl.value = btn.dataset.url;
          switchView("home");
          fetchInfo();
        });
      });
    } catch (err) {
      setAlert(els.historyError, err.message);
      els.historyList.innerHTML = "";
    }
  }

  els.refreshHistoryBtn.addEventListener("click", loadHistory);
  els.clearHistoryBtn.addEventListener("click", () => {
    localStorage.removeItem(STORAGE_HISTORY);
    renderQuickHistory();
    loadHistory();
  });

  if (typeof ResizeObserver === "function") {
    const ro = new ResizeObserver(() => {
      const activePage = state.currentView === "history" ? els.viewHistory : els.viewHome;
      syncPagesHeight(activePage);
      const activeType = state.hasVideo ? state.mediaType : "audio";
      syncOptionsHeight(activeType === "video" ? els.videoOptions : els.audioOptions, true);
    });
    ro.observe(els.viewHome);
    ro.observe(els.viewHistory);
    ro.observe(els.videoOptions);
    ro.observe(els.audioOptions);
  }

  window.addEventListener("resize", () => {
    const activePage = state.currentView === "history" ? els.viewHistory : els.viewHome;
    syncPagesHeight(activePage, true);
    const activeType = state.hasVideo ? state.mediaType : "audio";
    syncOptionsHeight(activeType === "video" ? els.videoOptions : els.audioOptions, true);
    syncAllThumbs(true);
  });

  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(() => {
      const activePage = state.currentView === "history" ? els.viewHistory : els.viewHome;
      syncPagesHeight(activePage, true);
      const activeType = state.hasVideo ? state.mediaType : "audio";
      syncOptionsHeight(activeType === "video" ? els.videoOptions : els.audioOptions, true);
      syncAllThumbs(true);
    });
  }

  loadPrefs();
  syncPagesHeight(els.viewHome, true);
})();
