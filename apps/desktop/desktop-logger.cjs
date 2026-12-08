const { appendFile, mkdir, rename, stat, rm } = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");

const MAX_LOG_BYTES = 2 * 1024 * 1024;
const MAX_BACKUPS = 3;
const BLOCKED_KEYS = new Set([
  "token",
  "password",
  "cookie",
  "secret",
  "transcript",
  "prompt",
  "audio",
  "buffer",
]);

function sanitize(details) {
  if (!details || typeof details !== "object") return {};
  const clean = {};
  for (const [key, value] of Object.entries(details)) {
    if (BLOCKED_KEYS.has(key.toLowerCase())) continue;
    if (value === null || typeof value === "boolean") {
      clean[key] = value;
    } else if (typeof value === "number" && Number.isFinite(value)) {
      clean[key] = value;
    } else if (typeof value === "string") {
      clean[key] = value.slice(0, 400);
    }
  }
  return clean;
}

function systemSummary(appVersion) {
  return {
    app_version: String(appVersion || "0.1.0"),
    platform: `${process.platform}-${os.arch()}`,
    os_release: os.release(),
    cpus: os.cpus()?.length || 0,
    ram_total_mb: Math.round(os.totalmem() / 1048576),
    ram_free_mb: Math.round(os.freemem() / 1048576),
  };
}

function createDesktopLogger({
  directory,
  appVersion,
  getSessionFetch,
  getOrigin,
  getSessionId,
}) {
  const logsDir = path.join(directory, "logs");
  const logFile = path.join(logsDir, "desktop.log");
  let writeChain = Promise.resolve();
  let windowStart = 0;
  let windowCount = 0;

  async function rotateIfNeeded() {
    const info = await stat(logFile).catch(() => null);
    if (!info || info.size < MAX_LOG_BYTES) return;
    await rm(`${logFile}.${MAX_BACKUPS}`, { force: true }).catch(() => {});
    for (let i = MAX_BACKUPS - 1; i >= 1; i--) {
      await rename(`${logFile}.${i}`, `${logFile}.${i + 1}`).catch(() => {});
    }
    await rename(logFile, `${logFile}.1`).catch(() => {});
  }

  function write(level, event, details = {}) {
    const merged = details.session_id === undefined && getSessionId?.()
      ? { session_id: getSessionId(), ...details }
      : details;
    const line = JSON.stringify({
      ts: new Date().toISOString(),
      level,
      event: String(event).slice(0, 80),
      ...sanitize(merged),
    });
    writeChain = writeChain
      .then(async () => {
        await mkdir(logsDir, { recursive: true, mode: 0o700 });
        await rotateIfNeeded();
        await appendFile(logFile, line + "\n", { encoding: "utf8", mode: 0o600 });
      })
      .catch(() => {});
    return writeChain;
  }

  function report(level, event, details = {}, forceServer = false) {
    void write(level, event, details);
    if (!forceServer && level !== "ERROR" && level !== "WARNING") return;
    const now = Date.now();
    if (now - windowStart > 60000) {
      windowStart = now;
      windowCount = 0;
    }
    if (windowCount++ >= 20) return;
    const sessionFetch = getSessionFetch?.();
    const origin = getOrigin?.();
    if (!sessionFetch || !origin) return;
    const sessionId = details.session_id || getSessionId?.();
    const payload = {
      source: "DESKTOP",
      level,
      event,
      view: details.view || "student",
      code: details.code ? String(details.code).slice(0, 80) : undefined,
      exception_type: details.exception_type || undefined,
      session_id: sessionId ? String(sessionId).slice(0, 64) : undefined,
      platform: `${process.platform}-${os.arch()}`.slice(0, 40),
      app_version: String(appVersion || "0.1.0").slice(0, 40),
    };
    void sessionFetch(`${origin}/api/diagnostics/client`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Oral-Client": "desktop" },
      body: JSON.stringify(payload),
    }).catch(() => {});
  }

  return {
    logsDir,
    logFile,
    systemSummary: () => systemSummary(appVersion),
    writeLocal: (level, event, details) => write(level, event, details),
    info: (event, details, forceServer = false) =>
      forceServer ? report("INFO", event, details, true) : write("INFO", event, details),
    warn: (event, details) => report("WARNING", event, details),
    error: (event, details) => report("ERROR", event, details),
  };
}

module.exports = { createDesktopLogger };
