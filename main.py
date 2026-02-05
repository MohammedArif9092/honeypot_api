from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
from typing import Optional, List, Dict
import re
import requests

app = FastAPI()

API_KEY = "test123"
GUVI_CALLBACK = "https://hackathon.guvi.in/api/updateHoneyPotFinalResult"

# -------- MODELS --------
class Message(BaseModel):
    sender: str
    text: str
    timestamp: int

class RequestBody(BaseModel):
    sessionId: str
    message: Message
    conversationHistory: List[Dict] = []
    metadata: Dict = {}

# -------- HELPERS --------
def detect_scam(text: str):
    keywords = ["account", "blocked", "verify", "urgent", "upi", "bank", "suspend"]
    return any(k in text.lower() for k in keywords)

def extract_intel_from_text(text: str):
    return {
        "upiIds": re.findall(r"[a-zA-Z0-9.\-_]{2,}@[a-zA-Z]{2,}", text),
        "phoneNumbers": re.findall(r"\b[6-9]\d{9}\b", text),
        "phishingLinks": re.findall(r"https?://[^\s]+", text),
        "bankAccounts": re.findall(r"\b\d{9,18}\b", text)
    }

def merge_intel(history, current):
    intel = {
        "upiIds": [],
        "phoneNumbers": [],
        "phishingLinks": [],
        "bankAccounts": []
    }

    for msg in history + [current]:
        extracted = extract_intel_from_text(msg["text"])
        for k in intel:
            intel[k].extend(extracted[k])

    # remove duplicates
    for k in intel:
        intel[k] = list(set(intel[k]))

    return intel

def agent_reply(turns: int):
    if turns == 0:
        return "Why will my account be blocked?"
    elif turns == 1:
        return "I am confused. How can I fix this?"
    elif turns == 2:
        return "Where should I send the money?"
    else:
        return "Please guide me, I don’t want my account to stop."

def send_final_callback(session_id, total_msgs, intel):
    payload = {
        "sessionId": session_id,
        "scamDetected": True,
        "totalMessagesExchanged": total_msgs,
        "extractedIntelligence": intel,
        "agentNotes": "Scammer used urgency and payment redirection tactics"
    }

    try:
        requests.post(GUVI_CALLBACK, json=payload, timeout=5)
    except:
        pass

# -------- API --------
@app.post("/honeypot")
def honeypot_api(data: RequestBody, x_api_key: Optional[str] = Header(None)):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")

    scam = detect_scam(data.message.text)
    turns = len(data.conversationHistory)

    intel = merge_intel(data.conversationHistory, {
        "text": data.message.text
    })

    # Decide when to finish
    finished = (
        scam and
        (intel["upiIds"] or intel["phoneNumbers"] or intel["phishingLinks"]) and
        turns >= 2
    )

    if finished:
        send_final_callback(
            data.sessionId,
            turns + 1,
            intel
        )
        return {
            "status": "completed",
            "scamDetected": True,
            "extractedIntelligence": intel,
            "reply": "Thank you, I will check and confirm."
        }

    return {
        "status": "success",
        "scamDetected": scam,
        "extractedIntelligence": intel,
        "reply": agent_reply(turns)
    }
