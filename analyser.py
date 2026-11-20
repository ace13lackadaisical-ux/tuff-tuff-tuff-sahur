import json
import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    api_key=os.getenv("GEMINI_API_KEY"),
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/"
)
MODELS = ["gemini-3.5-flash", "gemini-3.8-flash", "gemini-2.5-flash"]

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

def split_sentences(text):
    text = text.replace("\n", " ")  # FIXED: keep a space so words aren't glued together
    pieces = text.split(".")
    sentences = []
    for piece in pieces:
        piece = " ".join(piece.split())  # FIXED: collapse repeated whitespace
        if piece != "":
            sentences.append(piece)
    return sentences

def plain(text):
    text = text.replace('“','"').replace('”', '"').replace("’", "'").replace("‘", "'")
    return " ".join(text.lower().split())  # FIXED: whitespace-insensitive matching

def find_line(quote, sentences):
    quote = quote.strip().rstrip(".")
    line = 1
    for sentence in sentences:
        if plain(quote) in plain(sentence):  # FIXED: Removed trailing ()
            return line
        line += 1
    return 0

def verify_flags(llm_flags, sentences):
    verified = []
    for flag in llm_flags:
        line = find_line(flag["quote"], sentences)
        if line == 0:
            pass
        else:
            flag["line"] = line
            flag["sentence"] = sentences[line-1]
            flag["severity"] = int(flag["severity"])
            verified.append(flag)
    return verified

def risk_score(flags):
    severe = []
    mild = []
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
        if category not in severe:
            score += 1
            
    if score > 10:
        score = 10
    return score

def verdict(score):
    if score > 6:
        return True
    return False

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

def clean_json(reply):
    start = reply.find("{")
    end = reply.rfind("}")
    return reply[start:end+1]

def ask_ai(text):
    for model in MODELS:
        try:
            response = client.chat.completions.create(
                model=model,  # FIXED: Added missing comma
                messages=[{"role": "user", "content": build_prompt(text)}],
            )
            reply = response.choices[0].message.content  # FIXED: .messages to .message
            return json.loads(clean_json(reply))
        except Exception as error:
            raise Exception("All models are busy. try again later pls")  # FIXED: Placed outside loop so it only fires if all models fail

def scan(text, ai_result):
    sentences = split_sentences(text)
    flags = verify_flags(ai_result["flags"], sentences)  # FIXED: Added quotes around "flags"
    score = risk_score(flags)
    concern = verdict(score)
    alt = []
    if concern:
        alt = ai_result["alternatives"]
    return {
        "app_name": ai_result["app_name"],  # FIXED: Pulling specific key instead of whole dict
        "flags": flags,
        "score": score,
        "privacy_concern": concern,
        "alternatives": alt
    }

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
        print("   ", flag["sentence"])  # FIXED: Brackets and split into separate line
        print("   Why concerning:   ", flag["meaning"])
        
    print("Risk score: ", result["score"], "/10")
    if result["privacy_concern"]:
        print("verdict: privacy concern")
        for alt in result["alternatives"]:  # FIXED: "alternative" to "alternatives"
            print("Try", alt["name"], ": ", alt["reason"])
    else:
        print("verdict: no major privacy concern")

def analyse(text):
    ask_ai(text)
    scan(text, ai_result)
    return