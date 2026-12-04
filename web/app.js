/*
app.js — the browser-side JavaScript.

This file runs INSIDE the browser (not on the server). It does 3 jobs:
    1. Watches for the user clicking the "Analyze" button.
    2. Sends the pasted text to our Python server (POST /analyze).
    3. Takes the JSON result back and draws it on the page.
*/

// --- Grab the HTML elements we need to talk to (by their id="...") ---
const input = document.getElementById("tc-input");        // the big text box
const btn = document.getElementById("analyze-btn");       // the Analyze button
const status = document.getElementById("status");         // the little status text
const results = document.getElementById("results");       // the area where results appear

// EXPLAINER: Pick a CSS color class based on the score (high risk = red, etc.)
function scoreClass(score) {
  if (score >= 7) return "score-high";   // 7-10 -> red
  if (score >= 4) return "score-mid";    // 4-6  -> orange
  return "score-low";                    // 0-3  -> green
}

// EXPLAINER: Safety helper. We display AI-generated text on the page, so we
// escape it first. This prevents malicious text from running as HTML/script.
function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;      // setting textContent treats it as plain text, not HTML
  return div.innerHTML;       // reads back the now-safe version
}

// EXPLAINER: Build the results section of the page from the JSON data.
function render(data) {
  // Turn each "flag" (a risky sentence) into a styled card.
  const flagsHtml = (data.flags || [])
    .map((f) => {
      const sev = Number(f.severity) || 1;
      return `
        <div class="flag sev-${sev}">
          <p class="quote">“${escapeHtml(f.quote)}”</p>
          <p class="meaning">${escapeHtml(f.meaning)}</p>
          <div class="meta">
            <span>${escapeHtml(f.category)}</span>
            <span>severity ${sev}</span>
            <span>line ${f.line}</span>
          </div>
        </div>`;
    })
    .join("");   // glue all the card strings into one big string

  // Build the "safer alternatives" box, but only if the app is risky.
  let altsHtml = "";
  if (data.privacy_concern && data.alternatives && data.alternatives.length) {
    const items = data.alternatives
      .map(
        (a) => `<div class="alt"><strong>${escapeHtml(a.name)}</strong><p>${escapeHtml(
          a.reason
        )}</p></div>`
      )
      .join("");
    altsHtml = `<div class="alts"><h3>Safer alternatives</h3>${items}</div>`;
  }

  // The big score card + everything else, written as HTML.
  results.innerHTML = `
    <div class="score-card">
      <div class="score-circle ${scoreClass(data.score)}">${data.score}/10</div>
      <div class="score-details">
        <h2>${escapeHtml(data.app_name || "Unknown app")}</h2>
        <p>${
          data.privacy_concern
            ? "⚠️ Privacy concern detected"
            : "✅ No major privacy concern"
        } · ${data.flags ? data.flags.length : 0} risky statements</p>
      </div>
    </div>
    <div class="flags">${flagsHtml}</div>
    ${altsHtml}
  `;
  results.classList.remove("hidden");   // make the results area visible
}

// EXPLAINER: The main action — runs when the user clicks Analyze.
async function analyze() {
  const text = input.value.trim();
  if (!text) {                              // nothing typed? tell them and stop
    status.textContent = "Paste some text first.";
    return;
  }

  btn.disabled = true;                      // prevent double-clicking
  status.textContent = "Analyzing… this can take a few seconds.";
  results.classList.add("hidden");          // hide old results

  try {
    // Send the text to our Python server as JSON.
    const res = await fetch("/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await res.json();          // read the JSON the server sent back
    if (!res.ok) throw new Error(data.error || "Request failed");
    render(data);                           // draw the results
    status.textContent = "";
  } catch (err) {
    // If anything went wrong, show a red error box.
    results.innerHTML = `<div class="error">${escapeHtml(err.message)}</div>`;
    results.classList.remove("hidden");
    status.textContent = "";
  } finally {
    btn.disabled = false;                   // always re-enable the button
  }
}

// EXPLAINER: Connect the button so clicking it runs analyze().
btn.addEventListener("click", analyze);