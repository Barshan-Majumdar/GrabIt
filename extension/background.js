if (typeof importScripts === "function" && typeof globalThis.browser === "undefined") {
  importScripts("vendor/browser-polyfill.min.js");
}

const MENU_PARENT = "GrabIt-parent";
const MENU_VIDEO = "GrabIt-video";
const MENU_AUDIO = "GrabIt-audio";

const activeTimers = new Map();

function sanitizeDownloadFilename(name) {
  const cleaned = String(name || "download")
    .replace(/[<>:"/\\|?*\x00-\x1f]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/^\.+/, "");
  return cleaned || "download";
}

async function setBadge(text, color) {
  try {
    await browser.action.setBadgeText({ text: text || "" });
    if (color) {
      await browser.action.setBadgeBackgroundColor({ color });
    }
  } catch {
    // ignore badge errors in unsupported contexts
  }
}

function scheduleBadgeClear(delayMs = 5000) {
  setTimeout(() => {
    setBadge("", "#181816");
  }, delayMs);
}

async function setupContextMenus() {
  try {
    await browser.contextMenus.removeAll();
    browser.contextMenus.create({
      id: MENU_PARENT,
      title: "Download with GrabIt",
      contexts: ["page", "link", "video"],
    });
    browser.contextMenus.create({
      id: MENU_VIDEO,
      parentId: MENU_PARENT,
      title: "Download video",
      contexts: ["page", "link", "video"],
    });
    browser.contextMenus.create({
      id: MENU_AUDIO,
      parentId: MENU_PARENT,
      title: "Download audio only",
      contexts: ["page", "link", "video"],
    });
  } catch (err) {
    console.warn("Context menu setup error:", err);
  }
}

browser.runtime.onInstalled.addListener(() => {
  setupContextMenus();
});

browser.runtime.onStartup.addListener(() => {
  setupContextMenus();
});

async function getConfig() {
  const data = await browser.storage.local.get(["serverUrl", "prefs"]);
  return {
    serverUrl: (data.serverUrl || "http://localhost:8765").replace(/\/+$/, ""),
    prefs: data.prefs || {
      type: "video",
      quality: "best",
      audio_format: "mp3",
      bitrate: 192,
    },
  };
}

async function apiJson(serverUrl, path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.json);
  }
  const resp = await fetch(`${serverUrl}${path}`, { ...options, headers });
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

async function saveJobState(jobState) {
  await browser.storage.local.set({ activeJob: jobState });
}

async function pollAndFinishJob(jobId, serverUrl) {
  if (activeTimers.has(jobId)) {
    clearTimeout(activeTimers.get(jobId));
  }

  const tick = async () => {
    try {
      const p = await apiJson(serverUrl, `/api/progress/${encodeURIComponent(jobId)}`);
      const pct = Math.round(p.progress || 0);

      await saveJobState({
        job_id: jobId,
        status: p.status,
        progress: pct,
        queue_position: p.queue_position,
        title: p.title,
        quality: p.quality,
        quality_note: p.quality_note,
        filename: p.filename,
        error: p.error,
        updated_at: Date.now(),
      });

      if (p.status === "queued") {
        await setBadge("Q", "#b45309");
      } else if (p.status === "downloading" || p.status === "processing") {
        await setBadge(`${pct}%`, "#115e46");
      } else if (p.status === "completed") {
        activeTimers.delete(jobId);
        await setBadge("OK", "#22c55e");
        const downloadUrl = `${serverUrl}/api/file/${encodeURIComponent(jobId)}`;
        const safeName = sanitizeDownloadFilename(p.filename);
        await browser.downloads.download({
          url: downloadUrl,
          filename: safeName,
          saveAs: false,
        });
        scheduleBadgeClear(5000);
        return;
      } else if (p.status === "failed") {
        activeTimers.delete(jobId);
        await setBadge("ERR", "#ef4444");
        scheduleBadgeClear(6000);
        return;
      }

      const timer = setTimeout(tick, 1000);
      activeTimers.set(jobId, timer);
    } catch (err) {
      activeTimers.delete(jobId);
      await saveJobState({
        job_id: jobId,
        status: "failed",
        progress: 0,
        error: err.message,
        updated_at: Date.now(),
      });
      await setBadge("ERR", "#ef4444");
      scheduleBadgeClear(6000);
    }
  };

  await tick();
}

async function startDownloadJob(payload) {
  const { serverUrl } = await getConfig();

  await setBadge("...", "#115e46");
  const start = await apiJson(serverUrl, "/api/download", {
    method: "POST",
    json: payload,
  });

  await saveJobState({
    job_id: start.job_id,
    status: start.status || "queued",
    progress: 0,
    queue_position: start.queue_position,
    title: "Starting download...",
    updated_at: Date.now(),
  });

  pollAndFinishJob(start.job_id, serverUrl);
  return start;
}

browser.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId !== MENU_VIDEO && info.menuItemId !== MENU_AUDIO) {
    return;
  }
  const targetUrl = info.srcUrl || info.linkUrl || info.pageUrl || tab?.url || "";
  if (!targetUrl || !/^https?:\/\//i.test(targetUrl)) {
    await setBadge("ERR", "#ef4444");
    scheduleBadgeClear(4000);
    return;
  }

  try {
    const { prefs } = await getConfig();
    const isAudio = info.menuItemId === MENU_AUDIO;
    await startDownloadJob({
      url: targetUrl,
      type: isAudio ? "audio" : "video",
      quality: prefs.quality || "best",
      audio_format: prefs.audio_format || "mp3",
      bitrate: Number(prefs.bitrate || 192),
    });
  } catch (err) {
    await saveJobState({
      job_id: null,
      status: "failed",
      progress: 0,
      error: err.message,
      updated_at: Date.now(),
    });
    await setBadge("ERR", "#ef4444");
    scheduleBadgeClear(6000);
  }
});

browser.runtime.onMessage.addListener((message) => {
  if (message?.action === "startDownload") {
    return startDownloadJob(message.payload)
      .then((res) => ({ ok: true, data: res }))
      .catch((err) => ({ ok: false, error: err.message }));
  }
  return undefined;
});
