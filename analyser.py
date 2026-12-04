"""
analyser.py — the "brain" of the app.

Big picture:
    1. We take the raw Terms & Conditions text.
    2. We ask an AI (Google Gemini) to find the risky sentences.
    3. We DOUBLE-CHECK the AI: every quote it gives must actually appear in
       the real text, otherwise we throw it away (to stop the AI making things up).
    4. We turn all the risky sentences into a 0-10 risk score.

Nothing here talks to the web — it's just pure functions. server.py calls these.
"""

# --- Imports: tools we borrow from Python and other libraries ---
import json   # json lets us read/write JSON text (the format the AI replies in)
import os     # os lets us read environment variables like our secret API key
from dotenv import load_dotenv          # reads the .env file (where the API key lives)
from openai import OpenAI               # OpenAI-compatible client (Gemini speaks this language)

load_dotenv()  # actually load the .env file into memory now

# --- Create the AI client once, so we can reuse it ---
# This is the object that actually sends messages to Google's Gemini servers.
client = OpenAI(
    api_key=os.getenv("GEMINI_API_KEY"),          # our secret key, pulled from .env
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",  # Gemini's address
    max_retries=0,   # if a request fails, DON'T auto-retry (it caused 2-min hangs)
    timeout=45.0,    # give up on any single request after 45 seconds
)

# --- Which AI models to try, in order ---
# We try the first; if it's busy/errors we fall through to the next one.
# gemini-3.5-flash-lite was the most reliable; the others are fallbacks.
MODELS = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash"]

# --- The "rulebook" we give the AI ---
# Each risk area (Collection, Sharing, etc.) is rated 1 (mild) to 3 (severe).
# The AI reads this so it knows what counts as risky and how severe it is.
CATEGORY_GUIDE = """
Collection: 1 = name or email to make an account; 2 = device info, usage data, metadata;
            3 = precise location, contacts, health data or message content
Sharing: 1 = companies that help run the app; 2 = third parties or advertisers;
         3 = your data is sold
Retention: 1 = deleted when you close your account; 2 = kept "as long as necessary";
           3 = kept even after you delete your account
Your rights: 1 = they can change the terms; 2 = disputes go to arbitration;
             3 = you can't sue or join a class action
Your content: 1 = shown to others to run the service; 2 = used in their ads;
              3 = royalty-free licence forever, or used to train AI
"""


# EXPLAINER: Break the big block of text into a list of sentences.
# We split on periods (".") and tidy up spacing, so each item is one sentence.
def split_sentences(text):
    text = text.replace("\n", " ")          # turn line breaks into spaces (keeps words apart)
    pieces = text.split(".")                # cut the text wherever there's a "."
    sentences = []
    for piece in pieces:
        piece = " ".join(piece.split())      # collapse messy/extra spaces into single spaces
        if piece != "":                      # ignore empty leftover pieces
            sentences.append(piece)
    return sentences


# EXPLAINER: Make text "plain" so comparing two strings is forgiving.
# It lowercases everything, unifies curly quotes to straight ones, and
# collapses whitespace. That way slightly different formatting still matches.
def plain(text):
    text = text.replace('“','"').replace('”', '"').replace("’", "'").replace("‘", "'")
    return " ".join(text.lower().split())


# EXPLAINER: Given a quote from the AI, find which sentence it came from.
# Returns the 1-based line number, or 0 if the quote isn't actually in the text.
# This is our "lie detector" — a real quote will match a sentence.
def find_line(quote, sentences):
    quote = quote.strip().rstrip(".")        # trim spaces and a trailing "."
    line = 1
    for sentence in sentences:
        if plain(quote) in plain(sentence):  # is the quote contained in this sentence?
            return line                      # yes -> return its position
        line += 1
    return 0                                 # never found -> it was probably made up


# EXPLAINER: Keep only the AI flags whose quote we can actually find in the text.
# Each kept flag gets the real line number, the real sentence, and a numeric severity.
def verify_flags(llm_flags, sentences):
    verified = []
    for flag in llm_flags:
        line = find_line(flag["quote"], sentences)
        if line == 0:
            pass                             # quote not found -> drop this flag (it was fake)
        else:
            flag["line"] = line              # remember where it was
            flag["sentence"] = sentences[line-1]
            flag["severity"] = int(flag["severity"])
            verified.append(flag)            # keep the good flag
    return verified


# EXPLAINER: Turn the verified flags into a risk score from 0 to 10.
# A severe (level 3) risk in a category = +3 points; a mild one = +1 point.
# We only count each CATEGORY once (so 5 "sold your data" lines don't stack up).
def risk_score(flags):
    severe = []   # categories that appeared at severity 3
    mild = []     # categories that appeared at severity 1 or 2
    for flag in flags:
        if flag['severity'] == 3:
            if flag['category'] not in severe:
                severe.append(flag['category'])
        else:
            if flag['category'] not in mild:
                mild.append(flag['category'])

    score = 0
    for category in severe:
        score += 3
    for category in mild:
        if category not in severe:           # don't double-count a severe category
            score += 1

    if score > 10:                           # cap the score at 10
        score = 10
    return score


# EXPLAINER: Simple thumbs up/down. Above 6/10 we call it a privacy concern.
def verdict(score):
    if score > 6:
        return True
    return False


# EXPLAINER: Build the actual instruction text we send to the AI.
# We tell it exactly what JSON shape to reply in, and the rules to follow.
def build_prompt(text):
    return f"""You are checking terms and conditions for privacy risks, for teenagers.

Use ONLY these categories and severities:
{CATEGORY_GUIDE}

Reply with JSON only, in exactly this shape:
{{
  "app_name": "the app's name, or Unknown",
  "app_type": "Messaging, Social, Games, Fitness, Browser, Email or Other",
  "flags": [
    {{"quote": "exact words copied from the text",
      "category": "one category from the guide",
      "severity": 1, 2 or 3,
      "meaning": "one short sentence a 14-year-old understands"}}
  ],
  "alternatives": [
    {{"name": "a real app of the same type that collects less data",
      "reason": "one short sentence"}}
  ]
}}

Rules:
- Every quote must be copied word for word from the text. Never make one up.
- Don't flag sentences that protect the user, like "We do not sell your data".
- Read the WHOLE text and check every category. A long privacy policy
  usually has 8 to 15 risky sentences. Don't stop after a few.
- Give 2 or 3 alternatives.
- If you think it might lead to a loss in monatary value firsthand or secondhand, immediately disqualify the app
- Be direct and do not beat around the bush
- Don't talk nicely
Terms and conditions:
{text}"""


# EXPLAINER: The AI sometimes wraps its JSON in extra text or code fences.
# This slices out just the part between the first "{" and the last "}".
def clean_json(reply):
    start = reply.find("{")
    end = reply.rfind("}")
    return reply[start:end+1]


# EXPLAINER: Try each model until one answers. If a model is busy/errors,
# we move to the next instead of giving up. Only if ALL fail do we raise an error.
def ask_ai(text):
    last_error = None
    for model in MODELS:
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": build_prompt(text)}],
            )
            reply = response.choices[0].message.content   # the AI's text answer
            return json.loads(clean_json(reply))          # parse JSON and return it
        except Exception as error:
            last_error = error                            # remember why it failed, try next model
    raise Exception("All models are busy. try again later pls")  # every model failed


# EXPLAINER: The full pipeline. Take the AI's JSON + the original text and
# produce a tidy result: verified flags, score, verdict, and alternatives.
def scan(text, ai_result):
    sentences = split_sentences(text)
    flags = verify_flags(ai_result["flags"], sentences)   # drop made-up quotes
    score = risk_score(flags)
    concern = verdict(score)
    alt = []
    if concern:                                            # only suggest alternatives if risky
        alt = ai_result["alternatives"]
    return {
        "app_name": ai_result["app_name"],
        "flags": flags,
        "score": score,
        "privacy_concern": concern,
        "alternatives": alt,
    }


# EXPLAINER: If you run this file directly (python analyser.py), it acts as a
# command-line test: it analyses test_tc.txt and prints the results to the terminal.
if __name__ == "__main__":
    file = open("test_tc.txt", encoding="utf-8")
    text = file.read()
    file.close()

    ai_result = ask_ai(text)
    result = scan(text, ai_result)

    print("App: ", result["app_name"])
    print(len(result["flags"]), "flags found")

    for flag in result["flags"]:
        print("Line ", flag["line"], ": ", flag["quote"], " (", flag["category"], ": severity", flag["severity"])
        print("   ", flag["sentence"])
        print("   Why concerning:   ", flag["meaning"])

    print("Risk score: ", result["score"], "/10")
    if result["privacy_concern"]:
        print("verdict: privacy concern")
        for alt in result["alternatives"]:
            print("Try", alt["name"], ": ", alt["reason"])
    else:
        print("verdict: no major privacy concern")


# NOTE: This function looks unfinished (ai_result is undefined).
# It isn't used by the web app — server.py calls ask_ai() and scan() directly.
# You can safely delete it later.
def analyse(text):
    ask_ai(text)
    scan(text, ai_result)
    return