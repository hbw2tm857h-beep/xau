// LumnFx Discord app: slash commands over Discord's HTTP interactions API,
// running as a Cloudflare Worker. No gateway connection and no dependencies.
//
//   /open      trades and orders running now
//   /stats     the live track record in numbers, with the latest trades
//   /month     this month so far
//   /history   closed trades for one market
//   /backtest  what testing expects from each strategy, beside live results
//   /status    whether the bot is running and when it last checked
//   /calendar  this week's high-impact US news
//   /hours     which markets are open now
//   /glossary  a trading term explained
//   /alerts    choose which markets ping you (Gold, Crypto, US indices)
//   /help      what the bot does
//   /sentinel  public page: inside the Sentinel's mind (bot/src/sentinel.html)
//   /aurum     staff only: Aurum's research views (aurum/store/discord.json), with a menu
//
// Data comes from the public repo's state.json, journal.json and nursery.json,
// which the hourly run commits, so answers match #track-record.
// Secrets (set with `wrangler secret put`): DISCORD_BOT_TOKEN, ADMIN_KEY (for POST /admin/register).
// Vars (wrangler.toml): DISCORD_APP_ID, DISCORD_PUBLIC_KEY, GUILD_ID.

import {
  openText, statsText, statusText, historyText, monthText, backtestText, hoursText, glossaryText, calendarText, GLOSSARY,
} from "./data.js";

const RAW = "https://raw.githubusercontent.com/hbw2tm857h-beep/xau/main/";
const API = "https://discord.com/api/v10";
const EPHEMERAL = 64;

// Market alert roles, as used by signals.py's discord_role_mentions.
const ROLES = [
  { key: "gold", label: "Gold", id: "1573546702672236686" },
  { key: "crypto", label: "Crypto", id: "1573546792585273395" },
  { key: "us", label: "US indices", id: "1573546811111641098" },
];

// The fixed views from ORDER in aurum/discord_view.py. Per-market views are reached from the menu,
// which reads its options from discord.json.
const AURUM_VIEWS = [
  ["overview", "Overview"], ["quality", "Quality deciles"], ["calibration", "Calibration"], ["anatomy", "Failure anatomy"],
  ["causes", "Poor vs strong"], ["fingerprints", "Fingerprints"], ["quadrants", "Good/bad x won/lost"],
  ["rejection", "Rejections"], ["bot", "The bot's signals"], ["sides", "Long vs short"], ["hypotheses", "Hypotheses"],
  ["forward", "Forward test"], ["limits", "Evidence and limits"], ["example", "Example"],
  ["markets", "All markets"], ["smc", "SMC / ICT"], ["lexicon", "The language"],
].map(([value, name]) => ({ name, value }));

const MARKETS = [
  { name: "Gold", value: "gold" }, { name: "Bitcoin", value: "btc" },
  { name: "Ether", value: "eth" }, { name: "US indices", value: "us" },
];

export const COMMANDS = [
  { name: "open", description: "Trades and orders running right now", type: 1 },
  { name: "stats", description: "The live track record in numbers", type: 1 },
  { name: "month", description: "This month's results so far", type: 1 },
  { name: "history", description: "Closed trades for one market", type: 1, options: [
    { type: 3, name: "market", description: "Which market", required: true, choices: MARKETS }] },
  { name: "backtest", description: "What testing expects from each strategy, beside live results", type: 1 },
  { name: "status", description: "Is the bot running, and when did it last check?", type: 1 },
  { name: "calendar", description: "This week's high-impact US news", type: 1 },
  { name: "hours", description: "Which markets are open right now", type: 1 },
  { name: "glossary", description: "A trading term explained", type: 1, options: [
    { type: 3, name: "term", description: "Which term", required: true,
      choices: Object.entries(GLOSSARY).map(([value, [name]]) => ({ name, value })) }] },
  { name: "alerts", description: "Choose which markets ping you", type: 1 },
  { name: "help", description: "What the LumnFx bot can do", type: 1 },
  // Staff only (Manage Server): research stays out of member view.
  { name: "aurum", description: "Aurum research: opportunity quality, failure anatomy, forward test", type: 1,
    default_member_permissions: "32", options: [
      { type: 3, name: "view", description: "Which view (default: overview)", required: false, choices: AURUM_VIEWS }] },
];

// One view of the Aurum payload as an embed, with a menu to move between views.
function aurumView(p, view) {
  let embed;
  if (view === "example") {
    const ex = p.examples || [];
    embed = ex.length ? ex[Math.floor(Math.random() * ex.length)] : { title: "No examples yet", description: "Run a research cycle first." };
  } else {
    embed = (p.views || {})[view] || (p.views || {}).overview || { title: "Aurum", description: "No results yet." };
  }
  const components = [{
    type: 1,
    components: [{
      type: 3, custom_id: "aurum", placeholder: "Open another view",
      options: (p.order || []).map(([value, label, desc]) => ({ label, value, description: (desc || "").slice(0, 100), default: value === view })),
    }],
  }];
  if (view === "example") {
    components.push({ type: 1, components: [{ type: 2, style: 2, label: "Another example", custom_id: "aurumx:example" }] });
  }
  return { content: "", embeds: [embed], components };
}

const HELP = [
  "## LumnFx bot",
  "`/open` Trades and orders running right now.",
  "`/stats` The live track record: win rate, pips per market, profit factor and the latest trades.",
  "`/month` This month's results so far.",
  "`/history` Closed trades for one market.",
  "`/backtest` What testing expects from each strategy, beside live results.",
  "`/status` Whether the bot is running and when it last checked.",
  "`/calendar` This week's high-impact US news, in your own time zone.",
  "`/hours` Which markets are open right now.",
  "`/glossary` A trading term explained.",
  "`/alerts` Choose which markets ping you: Gold, Crypto, US indices.",
  "-# Only you can see the bot's replies. Alerts themselves are posted in the signal channels.",
].join("\n");

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json" } });

const reply = (content, extra = {}) =>
  ({ type: 4, data: { content, flags: EPHEMERAL, allowed_mentions: { parse: [] }, ...extra } });

function hex(s) {
  return new Uint8Array(s.match(/.{2}/g).map((b) => parseInt(b, 16)));
}

async function verify(publicKey, signature, timestamp, body) {
  try {
    const key = await crypto.subtle.importKey("raw", hex(publicKey), { name: "Ed25519" }, false, ["verify"]);
    return await crypto.subtle.verify("Ed25519", key, hex(signature), new TextEncoder().encode(timestamp + body));
  } catch {
    return false;
  }
}

async function load(name) {
  const r = await fetch(RAW + name, { cf: { cacheTtl: 60, cacheEverything: true } });
  if (!r.ok) throw new Error(`${name}: HTTP ${r.status}`);
  return r.json();
}

function alertButtons(memberRoles) {
  return [{
    type: 1,
    components: ROLES.map((r) => {
      const on = memberRoles.includes(r.id);
      return { type: 2, style: on ? 3 : 2, label: `${r.label}: ${on ? "on" : "off"}`, custom_id: `role:${r.key}` };
    }),
  }];
}

const ALERTS_TEXT = "## Your alerts\nTap a market to turn its pings on or off. Green means you'll be pinged.";

const option = (i, name) => (i.data.options || []).find((o) => o.name === name)?.value;

async function command(i, env) {
  const name = i.data.name;
  try {
    if (name === "open") {
      const [state, nursery] = await Promise.all([load("state.json"), load("nursery.json")]);
      return reply(openText(state, nursery));
    }
    if (name === "stats") {
      const [journal, nursery] = await Promise.all([load("journal.json"), load("nursery.json")]);
      return reply(statsText(journal, nursery));
    }
    if (name === "month" || name === "history" || name === "backtest") {
      const [journal, nursery] = await Promise.all([load("journal.json"), load("nursery.json")]);
      if (name === "month") return reply(monthText(journal, nursery));
      if (name === "backtest") return reply(backtestText(journal, nursery));
      return reply(historyText(journal, nursery, option(i, "market")));
    }
    if (name === "status") return reply(statusText(await load("state.json")));
    if (name === "calendar") return reply(calendarText(await load("calendar.json")));
    if (name === "aurum") return reply("", aurumView(await load("aurum/store/discord.json"), option(i, "view") || "overview"));
  } catch (e) {
    console.log(`/${name} failed: ${e.message}`);
    return reply("Couldn't load the latest data just now. Try again in a minute.");
  }
  if (name === "alerts") {
    if (!i.member) return reply("Use this in the LumnFx server.");
    return reply(ALERTS_TEXT, { components: alertButtons(i.member.roles) });
  }
  if (name === "hours") return reply(hoursText());
  if (name === "glossary") return reply(glossaryText(option(i, "term")));
  if (name === "help") return reply(HELP);
  return reply("Unknown command.");
}

async function component(i, env) {
  if (i.data.custom_id === "aurum" || i.data.custom_id === "aurumx:example") {
    const view = i.data.custom_id === "aurum" ? (i.data.values || [])[0] : "example";
    try {
      return { type: 7, data: aurumView(await load("aurum/store/discord.json"), view) };
    } catch (e) {
      console.log(`aurum view failed: ${e.message}`);
      return { type: 7, data: { content: "Couldn't load the latest Aurum results. Try again in a minute." } };
    }
  }
  const [kind, key] = (i.data.custom_id || "").split(":");
  const role = ROLES.find((r) => r.key === key);
  if (kind !== "role" || !role || !i.member) return { type: 6 };
  const roles = [...i.member.roles];
  const has = roles.includes(role.id);
  const r = await fetch(`${API}/guilds/${i.guild_id}/members/${i.member.user.id}/roles/${role.id}`, {
    method: has ? "DELETE" : "PUT",
    headers: { Authorization: `Bot ${env.DISCORD_BOT_TOKEN}`, "X-Audit-Log-Reason": "Member changed alerts with /alerts" },
  });
  if (!r.ok) {
    return { type: 7, data: { content: `${ALERTS_TEXT}\n-# Couldn't change ${role.label} just now. Try again.`,
      components: alertButtons(roles) } };
  }
  const now = has ? roles.filter((x) => x !== role.id) : [...roles, role.id];
  return { type: 7, data: { content: ALERTS_TEXT, components: alertButtons(now) } };
}

// Commands that need no network call answer directly.
const INSTANT = new Set(["alerts", "hours", "glossary", "help"]);

async function followUp(i, env) {
  const out = await command(i, env);
  const r = await fetch(`${API}/webhooks/${env.DISCORD_APP_ID}/${i.token}/messages/@original`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content: out.data.content, embeds: out.data.embeds, components: out.data.components,
      allowed_mentions: { parse: [] } }),
  });
  if (!r.ok) console.log(`/${i.data.name} follow-up: HTTP ${r.status}`);
}

// Registers the commands on the server. Runs after Discord's signed PING,
// which it sends whenever the interactions URL is saved in the developer portal.
async function register(env) {
  const r = await fetch(`${API}/applications/${env.DISCORD_APP_ID}/guilds/${env.GUILD_ID}/commands`, {
    method: "PUT",
    headers: { Authorization: `Bot ${env.DISCORD_BOT_TOKEN}`, "Content-Type": "application/json" },
    body: JSON.stringify(COMMANDS),
  });
  console.log(`register commands: HTTP ${r.status}`);
  return r.status;
}

// Re-registers the commands without a trip to the developer portal (new /aurum views, say).
// Needs the ADMIN_KEY secret; anything else is refused.
async function admin(req, env) {
  if (!env.ADMIN_KEY || req.headers.get("x-admin-key") !== env.ADMIN_KEY) return new Response("Forbidden", { status: 403 });
  if (new URL(req.url).pathname === "/admin/register" && req.method === "POST") {
    const status = await register(env);
    return json({ ok: status === 200, discord_status: status, commands: COMMANDS.length });
  }
  return new Response("Not found", { status: 404 });
}

export { Brain } from "./brain.js";
import { goldQuote } from "./brain.js";
import DESK_PAGE from "./desk.html";
import SENTINEL_PAGE from "./sentinel.html";
import DESK_CHART from "./desk/chart.js";
import DESK_INDICATORS from "./desk/indicators.js";

const sentinel = (env) => env.BRAIN.get(env.BRAIN.idFromName("gold"));

export default {
  async fetch(req, env, ctx) {
    // The paper desk: the page is public (it holds no data); its data needs the desk key.
    const path = new URL(req.url).pathname;
    if (path === "/desk" || path === "/desk/") {
      return new Response(DESK_PAGE, { headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache",
        "X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer" } });
    }
    // Inside the Sentinel's mind: public, like the record it reads from GitHub.
    if (path === "/sentinel" || path === "/sentinel/") {
      return new Response(SENTINEL_PAGE, { headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache",
        "X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer" } });
    }
    // live bid and ask for the desk's chart, every few seconds while the page is open
    if (path === "/desk/tick") {
      if (!env.DESK_KEY || req.headers.get("x-desk-key") !== env.DESK_KEY) return new Response("Forbidden", { status: 403 });
      return new Response(JSON.stringify(await goldQuote()), { headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
    }
    if (path === "/desk/chart.js" || path === "/desk/indicators.js") {
      return new Response(path.endsWith("chart.js") ? DESK_CHART : DESK_INDICATORS,
        { headers: { "Content-Type": "text/javascript; charset=utf-8", "Cache-Control": "no-cache" } });
    }
    if (path === "/desk/api") {
      if (!env.DESK_KEY || req.headers.get("x-desk-key") !== env.DESK_KEY) return new Response("Forbidden", { status: 403 });
      const r = await sentinel(env).fetch(new Request("https://sentinel/desk-data" + new URL(req.url).search));
      return new Response(r.body, { headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
    }
    if (new URL(req.url).pathname.startsWith("/admin/brain")) {
      if (!env.ADMIN_KEY || req.headers.get("x-admin-key") !== env.ADMIN_KEY) return new Response("Forbidden", { status: 403 });
      return sentinel(env).fetch(req);
    }
    if (new URL(req.url).pathname.startsWith("/admin/")) return admin(req, env);
    if (req.method !== "POST") return new Response("LumnFx bot", { status: 200 });
    const signature = req.headers.get("x-signature-ed25519");
    const timestamp = req.headers.get("x-signature-timestamp");
    const body = await req.text();
    if (!signature || !timestamp || !(await verify(env.DISCORD_PUBLIC_KEY, signature, timestamp, body))) {
      return new Response("Bad request signature", { status: 401 });
    }
    const i = JSON.parse(body);
    if (i.type === 1) {
      if (env.DISCORD_BOT_TOKEN) ctx.waitUntil(register(env));
      return json({ type: 1 });
    }
    if (i.type === 2) {
      // Answer at once with "thinking..." and fill the reply in afterwards, so a
      // slow GitHub fetch or a cold start can't hit Discord's 3-second limit.
      if (INSTANT.has(i.data.name)) return json(await command(i, env));
      ctx.waitUntil(followUp(i, env));
      return json({ type: 5, data: { flags: EPHEMERAL } });
    }
    if (i.type === 3) return json(await component(i, env));
    return json(reply("Unsupported interaction."));
  },
};
