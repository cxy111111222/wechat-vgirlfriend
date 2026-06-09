/**
 * OpenClaw plugin: WeChat ↔ Avatar Studio sync.
 *
 * openclaw-weixin emits message_sent but not message_received.
 * We capture the user prompt in before_agent_run and sync on agent_end
 * (with message_sent as a fallback when agent_end did not run).
 */
import { definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";

const DEFAULT_STUDIO = "http://127.0.0.1:8000";
const CHANNEL_WEIXIN = "openclaw-weixin";

/** @type {Map<string, { userContent: string, sessionKey: string, at: number }>} */
const pendingByRunId = new Map();

/** @type {Map<string, number>} */
const syncedRunIds = new Map();

/** @type {Map<string, number>} */
const recentIngest = new Map();

const DEDUPE_MS = 4000;
const PENDING_TTL_MS = 120_000;

function cfg(api) {
  const c = api.pluginConfig && typeof api.pluginConfig === "object" ? api.pluginConfig : {};
  const channels = Array.isArray(c.enabledChannels) ? c.enabledChannels : [CHANNEL_WEIXIN];
  return {
    studioUrl: String(c.studioUrl || process.env.AVATAR_STUDIO_URL || DEFAULT_STUDIO).replace(/\/$/, ""),
    enabledChannels: new Set(channels.map(String)),
    timeoutMs: Number(c.timeoutMs) > 0 ? Number(c.timeoutMs) : 8000,
  };
}

function isWeixinSession(sessionKey) {
  if (!sessionKey || typeof sessionKey !== "string") return false;
  if (sessionKey.includes(":cron:") || sessionKey.includes(":heartbeat")) return false;
  return sessionKey.includes("openclaw-weixin") || sessionKey.includes("@im.wechat");
}

function channelEnabled(set, channelId) {
  if (!channelId) return set.has(CHANNEL_WEIXIN);
  return set.has(channelId) || set.has(CHANNEL_WEIXIN);
}

function shouldSyncWeixin(ctx, enabledChannels) {
  if (isWeixinSession(ctx?.sessionKey)) return true;
  return channelEnabled(enabledChannels, ctx?.channelId);
}

function cleanMaps() {
  const now = Date.now();
  for (const [k, v] of pendingByRunId) {
    if (now - v.at > PENDING_TTL_MS) pendingByRunId.delete(k);
  }
  for (const [k, t] of syncedRunIds) {
    if (now - t > PENDING_TTL_MS) syncedRunIds.delete(k);
  }
  for (const [k, t] of recentIngest) {
    if (now - t > DEDUPE_MS * 3) recentIngest.delete(k);
  }
}

function extractMessageText(content) {
  if (typeof content === "string") return content;
  if (!Array.isArray(content)) return "";
  return content
    .filter((part) => part && typeof part === "object" && part.type === "text" && typeof part.text === "string")
    .map((part) => part.text)
    .join("\n");
}

/** Strip OpenClaw prompt metadata; keep the actual WeChat user text. */
function sanitizeUserContent(raw) {
  if (!raw || typeof raw !== "string") return "（微信消息）";
  let text = raw.trim();
  if (!text) return "（微信消息）";

  if (text.startsWith("Conversation info")) {
    const fenceMatch = text.match(/```(?:json)?[\s\S]*?```\s*\n([\s\S]+)/);
    if (fenceMatch) text = fenceMatch[1].trim();
    else {
      const fenceClose = text.indexOf("```\n\n");
      if (fenceClose >= 0) text = text.slice(fenceClose + 5).trim();
    }
  }

  const bracketTs = text.match(/^\[[^\]]+\]\s*([\s\S]+)/);
  if (bracketTs) text = bracketTs[1].trim();

  return text.slice(0, 4000) || "（微信消息）";
}

function lastTurnFromMessages(messages) {
  let userText = "";
  let assistantText = "";
  if (!Array.isArray(messages)) return { userText, assistantText };
  for (const message of messages) {
    if (!message || typeof message !== "object") continue;
    const text = extractMessageText(message.content).trim();
    if (!text) continue;
    if (message.role === "user") userText = text;
    if (message.role === "assistant") assistantText = text;
  }
  return { userText, assistantText };
}

function inferGestures(userText, assistantText) {
  const u = (userText || "").toLowerCase();
  if (/你好|(^|\s)hi\b|hello|嗨/.test(u)) {
    return { emotion: "happy", gestures: ["nod", "talk"] };
  }
  if (/[?？]|吗|什么|怎么|为何|why|how/.test(u)) {
    return { emotion: "thinking", gestures: ["think", "talk"] };
  }
  if (/谢谢|感谢|thanks|thank you/.test(u)) {
    return { emotion: "happy", gestures: ["nod", "talk"] };
  }
  if (/不行|不要|别|(^|\s)no\b|don't|cannot/.test(u)) {
    return { emotion: "neutral", gestures: ["shake_head", "talk"] };
  }
  return { emotion: "neutral", gestures: ["talk"] };
}

function buildPerformance(userText, assistantText) {
  const { emotion, gestures } = inferGestures(userText, assistantText);
  let at = 0;
  const out = [];
  for (const clip of gestures) {
    if (clip === "talk") {
      out.push({ clip, at_ms: at, duration_ms: null });
    } else {
      const dur = clip === "nod" ? 1200 : 1000;
      out.push({ clip, at_ms: at, duration_ms: dur });
      at += dur;
    }
  }
  return {
    version: "1.0",
    utterance: { text: assistantText, lang: "zh-CN" },
    performance: { emotion, gestures: out },
  };
}

function resolveSessionKey(ctx, event, pending) {
  return pending?.sessionKey || ctx?.sessionKey || event?.sessionKey;
}

async function postIngest(api, { sessionKey, userContent, assistantContent, externalId, runId }) {
  if (!sessionKey || !assistantContent) return;

  const dedupeKey = `${runId || sessionKey}::${assistantContent.slice(0, 120)}`;
  const now = Date.now();
  if (recentIngest.get(dedupeKey) && now - recentIngest.get(dedupeKey) < DEDUPE_MS) {
    return;
  }
  recentIngest.set(dedupeKey, now);

  const { studioUrl, timeoutMs } = cfg(api);
  const cleanUser = sanitizeUserContent(userContent);
  const body = {
    openclaw_session_key: sessionKey,
    messages: [
      {
        role: "user",
        content: cleanUser,
        channel: "wechat",
        external_id: externalId || undefined,
      },
      {
        role: "assistant",
        content: assistantContent,
        channel: "wechat",
        external_id: runId ? `wx_asst_${runId}` : undefined,
      },
    ],
    performance: buildPerformance(cleanUser, assistantContent),
  };

  const url = `${studioUrl}/hooks/openclaw/ingest`;
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    clearTimeout(timer);
    if (!response.ok) {
      const text = await response.text();
      api.logger.warn?.(
        `avatar-studio-sync: ingest HTTP ${response.status} ${text.slice(0, 200)}`,
      );
    } else {
      if (runId) syncedRunIds.set(runId, Date.now());
      api.logger.info?.(`avatar-studio-sync: synced session ${sessionKey.slice(0, 48)}…`);
    }
  } catch (err) {
    api.logger.warn?.(`avatar-studio-sync: ingest failed ${String(err)}`);
  }
}

async function syncTurn(api, { runId, sessionKey, userContent, assistantContent, externalId }) {
  if (!sessionKey || !isWeixinSession(sessionKey)) return;
  if (!assistantContent?.trim()) return;
  if (runId) {
    if (syncedRunIds.has(runId)) return;
    syncedRunIds.set(runId, Date.now());
  }

  cleanMaps();
  await postIngest(api, {
    sessionKey,
    userContent: sanitizeUserContent(userContent),
    assistantContent: assistantContent.trim(),
    externalId,
    runId,
  });
  if (runId) pendingByRunId.delete(runId);
}

export default definePluginEntry({
  id: "avatar-studio-sync",
  name: "Avatar Studio Sync",
  description: "Sync WeChat messages to Avatar Studio (studio.ingest)",
  register(api) {
    api.on("gateway_start", async () => {
      api.logger.info?.("avatar-studio-sync: plugin active (before_agent_run + agent_end + message_sent)");
    });

    api.on("before_agent_run", async (event, ctx) => {
      const { enabledChannels } = cfg(api);
      if (!shouldSyncWeixin(ctx, enabledChannels)) return;
      const sessionKey = ctx.sessionKey;
      if (!isWeixinSession(sessionKey)) return;
      const prompt = (event.prompt || "").trim();
      if (!prompt || !ctx.runId) return;
      cleanMaps();
      pendingByRunId.set(ctx.runId, {
        userContent: prompt,
        sessionKey,
        at: Date.now(),
      });
    });

    api.on("agent_end", async (event, ctx) => {
      const { enabledChannels } = cfg(api);
      if (!shouldSyncWeixin(ctx, enabledChannels)) return;
      if (!event.success) return;

      const pending = ctx.runId ? pendingByRunId.get(ctx.runId) : undefined;
      const sessionKey = resolveSessionKey(ctx, event, pending);
      if (!isWeixinSession(sessionKey)) return;

      const { userText, assistantText } = lastTurnFromMessages(event.messages);
      await syncTurn(api, {
        runId: ctx.runId,
        sessionKey,
        userContent: sanitizeUserContent(userText || pending?.userContent),
        assistantContent: assistantText,
        externalId: ctx.runId ? `wx_run_${ctx.runId}` : undefined,
      });
    });

    api.on("message_sent", async (event, ctx) => {
      const { enabledChannels } = cfg(api);
      if (!shouldSyncWeixin(ctx, enabledChannels)) return;
      if (!event.success) return;

      const runId = event.runId || ctx.runId;
      if (runId && syncedRunIds.has(runId)) return;

      const pending = runId ? pendingByRunId.get(runId) : undefined;
      const sessionKey = resolveSessionKey(ctx, event, pending);
      if (!isWeixinSession(sessionKey)) return;

      const assistantContent = (event.content || "").trim();
      if (!assistantContent) return;

      await syncTurn(api, {
        runId,
        sessionKey,
        userContent: sanitizeUserContent(pending?.userContent),
        assistantContent,
        externalId: runId ? `wx_run_${runId}` : undefined,
      });
    });
  },
});
