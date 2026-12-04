hejjo

## How to run it

```
pip install openai python-dotenv      # one-time: install the two dependencies
python3 server.py                     # starts the server on http://localhost:8000
```

Then open <http://localhost:8000>, paste some Terms & Conditions text, and click **Analyze**.
You need a `.env` file containing `GEMINI_API_KEY=...` (your Google Gemini API key).

## Code map (what each file does)

```
server.py            Web server + API. Serves the page and handles POST /analyze.
analyser.py          The "brain": asks Gemini for risky sentences, then VERIFIES
                     every quote against the real text, then scores 0-10.
web/index.html       Page skeleton: title, text box, button, results area.
web/style.css        Styling only (colors, layout). No logic.
web/app.js           Browser logic: reads the box, calls the API, draws results.
```

**How the pieces talk to each other:**

```
Browser (app.js)  --POST /analyze-->  server.py  --asks-->  analyser.py (Gemini)
      ^                                    |
      |                                    v
      +------------ JSON result <----------+   flags, score/10, verdict, alternatives
```

Every function in `analyser.py` and `server.py` has an `# EXPLAINER:` comment above it,
and the web files have a short header comment, so you can read the code top-to-bottom.

---

## Original build flowchart

Here's the build flowchart. It's organized so the **core (analyzer + API) is shared**, and only the "trigger" layer differs per platform — that's why you can start with one and add the others later without rewriting the brain.

## 1. High-level system flowchart

```
┌─────────────────────────────────────────────────────────────┐
│                      TRIGGER LAYER (pick one)                │
│                                                             │
│  [Browser/Safari Ext]  [PWA Share-Target]  [Android A11y]  [VPN Filter]
│   auto-finds T&C link   user shares text    reads screen     reads URLs
└───────────────┬─────────────────────────────────────────────┘
                │  extracted raw T&C text
                ▼
        ┌───────────────┐
        │  BACKEND API  │  POST /analyze  { text }
        │ (your Python) │
        └───────┬───────┘
                ▼
        ┌───────────────────────┐
        │  analyzer.py (brain)  │
        │  = your main.py,      │
        │    refactored         │
        └───────────┬───────────┘
                    │
      ┌─────────────┼───────────────┐
      ▼             ▼               ▼
  build_prompt   ask_ai()      scan()/verify
  (Gemini)      (model retry)  (quote check,
                                score, verdict)
                    │
                    ▼
        ┌───────────────────────┐
        │  JSON RESULT          │
        │  app_name, flags[],   │
        │  score/10, verdict,   │
        │  alternatives[]       │
        └───────────┬───────────┘
                    ▼
        ┌───────────────────────┐
        │  RESULT UI            │
        │  overlay / badge /    │
        │  notification         │
        └───────────────────────┘
```

## 2. Build order (do these in sequence)

```
STEP 1 ─► Refactor main.py ─► analyzer.py
         (pure functions, no CLI print)
              │
STEP 2 ─► Backend API ─► POST /analyze
         (Python http.server, zero deps)
              │
STEP 3 ─► PWA frontend (fastest proof)
         paste box + result display
              │
         ┌────┴─────┐
         ▼          ▼
STEP 4a        STEP 4b
Browser Ext    Gesture + share-target
(zero-step     (shake/swipe inside app)
 web)               │
         └────┬─────┘
              ▼
STEP 5 ─► Notifications (Web Push)
              │
STEP 6 ─► (OPTIONAL, later)
         VPN filter / Android A11y
```

## 3. What happens at runtime (the "smooth flow")

```
User opens a site / app
        │
        ▼
Trigger fires automatically
   (ext: on page load · PWA: share/shake · VPN: URL match)
        │
        ▼
Extract text ──► keyword check: has "terms|privacy|t&c|I agree"?
        │                                   │
       no ◄────────────────────────────────┘ yes
        │                                    │
   do nothing                                ▼
                                    POST /analyze
                                             │
                                             ▼
                              Gemini finds risky sentences
                                             │
                                             ▼
                              verify quotes against real text
                              (drop made-up ones)
                                             │
                                             ▼
                              score → verdict → alternatives
                                             │
                                             ▼
                        Overlay / badge / notification:
                        "⚠️ 7/10 — sells data + arbitration"
```

## 4. Folder structure you'll end up with

```
project/
├── analyzer.py          # refactored brain (from main.py)
├── server.py            # POST /analyze API (stdlib)
├── main.py              # keep as CLI test harness
├── .env                 # GEMINI_API_KEY
│
├── web/                 # PWA
│   ├── index.html
│   ├── app.js           # paste + gesture + call API
│   ├── style.css
│   ├── manifest.json    # PWA + share_target
│   └── sw.js            # service worker / notifications
│
└── extension/           # browser/Safari extension
    ├── manifest.json
    ├── content.js       # keyword detect + extract text
    ├── background.js    # fetch API + badge
    └── popup.html
```

**The key idea:** Steps 1–3 (analyzer + API + paste PWA) are ~**10–14 hrs** and give you a working product. Everything after is the "automation layer" bolted on top. You never rebuild the brain.

If this flowchart matches what you want, tell me **which trigger to build in Step 4** (browser extension vs gesture/share PWA vs VPN), then toggle to **Act mode** and I'll start with Step 1.