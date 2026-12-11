🇮🇱 [לגרסה בעברית](README.he.md)

# 🤖 ג'רבי: a WhatsApp group-chat bot for you and your friends

A funny, sarcastic Israeli teenager who lives in your group chat. It roasts (nicely), runs trivia, makes stickers, writes songs, makes dramatic decisions and summarizes what you missed. It runs for **$0**: Gemini free tier, free hosting and open-source libraries.

> [!CAUTION]
> ## ⚠️ READ THIS FIRST: ban risk on your personal number
> This bot uses **Baileys**, an *unofficial* WhatsApp Web client. Automating a WhatsApp account
> breaks WhatsApp's Terms of Service. **WhatsApp can temporarily or permanently ban the number it
> runs on.** By default it runs on **your personal number** (as a linked device), so the number at
> risk is *yours*: your chats, your groups, your account.
>
> The bot is built to keep a low profile. It only answers explicit triggers, uses human-like
> typing delays, never messages anyone first, caps replies per group per day and per user per
> minute, doesn't appear "online", and never sends bulk messages. **That lowers the risk. It
> doesn't remove it.**
>
> **Safer option: use a second number** (a cheap prepaid SIM or an eSIM). It's a one-line change:
> ```env
> WA_PHONE_NUMBER=9725XXXXXXXX   # the second SIM — your own number stays in ADMIN_NUMBER
> ```
> Then delete `data/auth/`, restart, and enter the pairing code on the *second* phone.
> Add that number to your groups. You remain the admin.
>
> **Tell your friends.** Put a message in the group like: *"There's a bot here (messages starting
> with 🤖). It only reads messages in this group, keeps them for up to 7 days, and you can
> `!אל תצלה אותי` to be left out of roasts."* People deserve to know an AI is reading the chat.

---

## What it does

| Trigger | What happens |
|---|---|
| `!בוט <anything>` / `!bot …` | Chats with you, in character |
| `@ג'רבי …` (typed) | Same |
| Reply to one of its messages | Continues the conversation |
| Photo with caption `!בוט …`, or reply `!בוט` to a photo | Looks at it and reacts, roasts or describes it |
| Reply `!בוט` to a voice note | Listens and answers (Gemini hears audio natively) |
| `!צלה @someone` | Friendly roast. Never about looks, weight, religion, ethnicity, disability, sexuality or family |
| `!אל תצלה אותי` | You're off the roast list **forever** |
| `!טריוויה [topic]` | Multiple-choice trivia. First correct answer gets a point |
| `!טבלה` | Group leaderboard |
| `!מה הייתם מעדיפים [topic]` | Would-you-rather as a **native WhatsApp poll** |
| `!סטיקר [text]` | Reply to a photo (or use it as the caption) → sticker, optional text on it |
| `!סכם` | Summary of what was said since the bot was last triggered |
| `!החלט פיצה או סושי` | A dramatic, over-the-top decision |
| `!שיר <topic>` | A short, funny, original Hebrew rhyme |
| `!עזרה` | Command list |

**Admin only** (you): `/vibe <chill|roaster|drama-queen|wise-old-man>`, `/forget`, `/status`, and `/groups` (in your private chat).

Every bot message starts with **🤖** so nobody confuses it with you. The bot **never** reacts to a
message that starts with 🤖, so two bots can't loop. It never reacts to your normal messages, only to the triggers above.

---

## Quick start (local, ~10 minutes)

You need **Node.js 22+** ([nodejs.org](https://nodejs.org)) and git.

```bash
git clone <this repo> && cd open-cnc-for-all/whatsapp-bot
npm install
cp .env.example .env
```

### 1. Try it without WhatsApp first
```bash
npm run cli            # fake group in your terminal: you + dana + avi + noa
npm run cli < demo.txt # or replay a scripted demo
```
Without a Gemini key it uses canned "mock" answers, so you can test every command offline.
Inside the CLI: `dana: !בוט מה קורה`, `:as avi`, `:reply …`, `:img`, `:replyimg !סטיקר`, `:dm /status`, `:help`.

### 2. Get a free Gemini key
[aistudio.google.com/apikey](https://aistudio.google.com/apikey) → *Create API key* → put it in `.env` as `GEMINI_API_KEY=`.
Run `npm run cli` again. Now the answers are real.

### 3. Connect WhatsApp
In `.env` set `ADMIN_NUMBER=9725XXXXXXXX` (your number: digits only, 972 instead of the leading 0). Then:
```bash
npm run build && npm start
```
A box with a **pairing code** appears in the terminal. On your phone go to WhatsApp → Settings → **Linked devices** →
**Link a device** → **Link with phone number instead**, and type the code. That's it. The login is saved in `data/auth/`.

### 4. Pick the groups
Open your own chat (**"Message yourself"**) and send `/groups`. The bot replies with every group and its id.
Copy the ids you want into `.env`:
```env
ALLOWED_GROUPS=120363012345678901@g.us,120363098765432109@g.us
```
Restart. Start with a **test group** (just you and one friend) before adding the real ones.

For 24/7 hosting, see **[DEPLOY.md](DEPLOY.md)** (free Oracle Cloud VM, or your Windows PC).

---

## Configuration

Everything is in `.env` (documented line by line in [`.env.example`](.env.example)). The most useful settings:

| Key | Default | |
|---|---|---|
| `BOT_NAME` / `BOT_ALIASES` | ג'רבי / jarvi | Names that work with `@` |
| `DEFAULT_VIBE` | roaster | Starting personality |
| `SLANG_LEVEL` | 4 | 1 = clean Hebrew … 5 = וואלה יא כפרה |
| `LLM_PROVIDER` | gemini | `gemini` · `groq` · `claude` · `mock`: **one-line swap** |
| `GEMINI_MODEL` → `GEMINI_FALLBACK_MODEL` | gemini-3.8-flash → gemini-3.8-flash-lite | Falls back automatically when the first one runs out |
| `LLM_RPM` / `LLM_RPD` | 5 / 20 | Free-tier budget of the main model |
| `FALLBACK_RPM` / `FALLBACK_RPD` | 15 / 500 | Budget of the fallback model |
| `USER_TRIGGERS_PER_MIN` | 5 | Per-person rate limit |
| `GROUP_DAILY_CAP` | 150 | Bot replies per group per day |
| `HEAVY_COOLDOWN_SEC` | 30 | Cooldown for `!סטיקר` / `!סכם` per group |
| `REPLY_DELAY_MIN_MS` / `MAX` | 1000 / 4000 | Human-like "typing…" delay |

### Free-tier limits: please check yours
Google changes the Gemini free tier often, and limits differ per project. When this was written,
reports showed roughly **Flash: 5 requests/min, 20/day** and **Flash-Lite: 15/min, 500/day**. Google doesn't guarantee these numbers.
Open **AI Studio → Usage & limits** for *your* key, then set `LLM_*` and `FALLBACK_*` a little **below** the real numbers.
The bot counts every request (per minute in memory, per day in SQLite, so restarts don't reset it):
1. It uses Flash until that day's budget is spent, then switches to Flash-Lite.
2. On a 429 error it backs off, retries once, then moves to the next model.
3. When everything is spent it replies *"אני גמור, תחזרו מחר 😴"* and goes quiet. No crashes, and no surprise bills (the free tier has no card attached).

At startup the bot also checks with Google that the configured model names exist for your key, and logs a warning with the available Flash models if one doesn't.

### Personality
[`personality.md`](personality.md) is the system prompt. Edit it freely. It's re-read on every message, so no restart is needed.
Vibes live in [`personas/`](personas/). Add `personas/pirate.md` and `/vibe pirate` works.
The safety rules (no roasting looks, religion and so on) are in code, so editing the file can't remove them.

### Switching LLM
```env
LLM_PROVIDER=groq        # GROQ_API_KEY=…  (free tier; text only, so photos/voice are skipped)
LLM_PROVIDER=claude      # ANTHROPIC_API_KEY=…  (paid; photos yes, voice no)
```
Adding another provider means one file in `src/llm/` implementing `LLMProvider`, plus one `case` in `src/llm/index.ts`.

---

## Privacy

- It only stores messages from groups in `ALLOWED_GROUPS` (plus your private admin chat for commands). Everything else is ignored, not stored.
- It keeps at most **200 messages per group** and **deletes anything older than 7 days** (checked every 6 hours).
- Group "memory" is a short rolling summary of running jokes, refreshed every ~30 bot interactions.
- `/forget` (admin, inside the group) wipes that group's stored messages and memory immediately.
- Text and media you trigger the bot with are sent to the LLM provider (Google for Gemini). On the free tier,
  [Google may use that data to improve its products](https://ai.google.dev/gemini-api/terms). Say so in your group message.
- `data/` (WhatsApp login + database) and `.env` are git-ignored. API keys are redacted from logs.

---

## Adding a command: one file

Create `src/commands/ping.ts`:
```ts
import { defineCommand } from './types.js';

export default defineCommand({
  name: 'ping',
  aliases: ['פינג', 'ping'],      // what people type after "!"
  prefix: '!',
  description: 'בודק שאני ער',
  async run(ctx) {
    await ctx.reply('פונג 🏓');   // 🤖, typing delay, limits: all automatic
  },
});
```
It's picked up automatically, and it shows up in `!עזרה`. Use `ctx.ask(task, text, { instructions })` to call the LLM
with the persona, `ctx.sendPoll`, `ctx.sendSticker`, `ctx.store`, etc. Set `usesLLM: true` to get the tired message when the budget is gone,
and `heavy: true` for a per-group cooldown.

---

## Project layout

```
src/
  index.ts            boot, wiring, graceful shutdown
  bot.ts              pipeline: anti-loop → allowed chat → store → trigger → limits → command
  cli.ts              npm run cli (fake group)
  config.ts           .env schema (zod)
  core/               triggers, anti-loop, limits, persona, text helpers
  commands/           one file per command (auto-loaded)
  llm/                LLMProvider + gemini / groq / claude / mock + free-tier budget manager
  transport/          Transport interface, Baileys (WhatsApp), fake (CLI/tests)
  db/store.ts         SQLite: messages, scores, opt-outs, usage counters, settings
  util/               logger (pino + rotation), sticker maker, media, alerts
personality.md, personas/   the bot's character
test/                 unit + end-to-end tests (npm test)
```

## Scripts
| | |
|---|---|
| `npm run cli` | Fake group chat in the terminal |
| `npm test` | Unit + end-to-end tests |
| `npm run build` / `npm start` | Compile / run for real |
| `npm run dev` | Run from source (tsx) |
| `npm run typecheck` | Type-check everything |

## Troubleshooting
- **No pairing code / "could not get a pairing code".** Check that `ADMIN_NUMBER` (or `WA_PHONE_NUMBER`) is digits only with the country code (`9725…`, no `+`, no leading 0). Codes expire in about a minute, so restart for a new one.
- **Bot doesn't answer in the group.** Is the group id in `ALLOWED_GROUPS`? Did you restart? Does the message *start* with `!בוט`?
- **"LOGGED OUT" in the logs.** WhatsApp unlinked the device. Restart and pair again. If it happens repeatedly, stop the bot for a few days; WhatsApp may be suspicious of the number.
- **Always "tired".** Send `/status` in your private chat to see today's usage per model. Check your real limits in AI Studio.
- **Two copies running** → "session replaced". Run exactly one instance.
