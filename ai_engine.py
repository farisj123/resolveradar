"""ResolveRadar AI engine: triage, SLA risk, sentiment, knowledge matching.
Deterministic, explainable scoring (no external model needed).
© 2026 Faris Ali Javed. All rights reserved.
"""
import re, math
from datetime import datetime, timezone, timedelta

CATEGORIES = {
 "Network & Wi-Fi": ["wifi","wi-fi","internet","network","vpn","ethernet","dns","router","connection drops","offline"],
 "Accounts & Access": ["password","login","log in","sign in","locked","mfa","authenticator","access denied","permission","account"],
 "Hardware": ["laptop","screen","keyboard","mouse","printer","battery","charger","monitor","headset","broken","hardware"],
 "Software & Apps": ["outlook","teams","excel","word","app crashes","software","install","update","error message","freezes"],
 "Email & Collaboration": ["email","mailbox","calendar","meeting","sharepoint","onedrive","spam","phishing"],
 "Security": ["virus","malware","phishing","suspicious","hacked","ransomware","security","breach","scam"],
}
URGENCY = {"urgent":18,"critical":25,"asap":18,"immediately":20,"emergency":25,"down":15,"outage":22,
 "everyone":16,"whole team":16,"cannot work":20,"can't work":20,"blocked":14,"deadline":12,"today":8}
NEGATIVE = ["angry","frustrated","terrible","awful","again","still not","useless","unacceptable","furious","disappointed"]
SLA_HOURS = {"P1":4,"P2":8,"P3":24,"P4":72}

def classify(text):
    t = (text or "").lower()
    scores = {}
    for cat, words in CATEGORIES.items():
        scores[cat] = sum(3 if " " in w else 2 for w in words if w in t)
    cat = max(scores, key=scores.get) if max(scores.values()) else "General IT"
    conf = 55 if cat=="General IT" else min(96, 62 + scores[cat]*6)
    urgency = sum(v for k,v in URGENCY.items() if k in t)
    sentiment = "Frustrated" if any(w in t for w in NEGATIVE) else ("Urgent" if urgency>=18 else "Calm")
    if urgency >= 35 or ("outage" in t and urgency>=20): priority="P1"
    elif urgency >= 18: priority="P2"
    elif urgency >= 8: priority="P3"
    else: priority="P4"
    team = {"Network & Wi-Fi":"Network Operations","Accounts & Access":"Identity & Access",
      "Hardware":"Device Support","Software & Apps":"Application Support",
      "Email & Collaboration":"Collaboration Services","Security":"Security Operations"}.get(cat,"Service Desk")
    return {"category":cat,"confidence":conf,"priority":priority,"sentiment":sentiment,
            "urgency_score":min(100,urgency*2),"assigned_team":team,
            "sla_hours":SLA_HOURS[priority]}

def tokens(text):
    return set(re.findall(r"[a-z0-9]{3,}", (text or "").lower())) - {
      "the","and","for","with","not","this","that","have","from","when","please","help"}

def similarity(a,b):
    A,B = tokens(a), tokens(b)
    if not A or not B: return 0.0
    return len(A&B)/math.sqrt(len(A)*len(B))

def risk_score(ticket, now=None):
    """0-100 SLA breach risk: priority weight + elapsed SLA + sentiment + duplicates."""
    now = now or datetime.now(timezone.utc)
    created = ticket["created_at"]
    if isinstance(created,str):
        created = datetime.fromisoformat(created.replace("Z","+00:00"))
    if created.tzinfo is None: created = created.replace(tzinfo=timezone.utc)
    sla = SLA_HOURS.get(ticket.get("priority","P4"),72)
    elapsed_h = max(0,(now-created).total_seconds()/3600)
    frac = elapsed_h/sla
    base = {"P1":45,"P2":32,"P3":18,"P4":8}.get(ticket.get("priority","P4"),8)
    score = base + min(45, frac*45)
    if ticket.get("sentiment")=="Frustrated": score += 6
    if ticket.get("status") in ("Solved","Closed"): return 0
    if frac >= 1: score = max(score, 92)
    return int(min(100, round(score)))

def sla_deadline(priority, created=None):
    created = created or datetime.now(timezone.utc)
    return created + timedelta(hours=SLA_HOURS.get(priority,"P4") if False else SLA_HOURS[priority])

def assistant_reply(message, kb_articles):
    c = classify(message)
    best, best_sim = None, 0
    for a in kb_articles:
        s = similarity(message, a["title"]+" "+a["body"]+" "+a.get("tags",""))
        if s > best_sim: best, best_sim = a, s
    steps = {
     "Network & Wi-Fi":"Restart the router, forget and rejoin the Wi-Fi network, then test a wired connection if you can.",
     "Accounts & Access":"Check Caps Lock, try the self-service password reset, and confirm your authenticator app time is set automatically.",
     "Hardware":"Power the device fully off for 30 seconds, check cables/charger, and try a known-good peripheral.",
     "Software & Apps":"Close and reopen the app, install pending updates, then restart the device.",
     "Email & Collaboration":"Check Outlook on the web — if mail works there, restart the desktop app and rebuild the profile only if advised.",
     "Security":"Do not click links or enter credentials. Disconnect from Wi-Fi if you suspect malware and contact Security Operations.",
     "General IT":"Restart the device once and note the exact error message and when it started."}[c["category"]]
    reply = f"This looks like {c['category']} ({c['confidence']}% confidence), suggested {c['priority']} for {c['assigned_team']}. First try: {steps}"
    if best and best_sim > 0.12:
        reply += f" Our knowledge article “{best['title']}” may fix it without a ticket."
    return {"reply":reply,"classification":c,
            "article": ({"id":best["id"],"title":best["title"]} if best and best_sim>0.12 else None)}
