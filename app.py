"""ResolveRadar — AI voice/chat triage + SLA risk radar + knowledge self-heal.
By Faris Ali Javed. © 2026 Faris Ali Javed. All rights reserved.
Stdlib-only Python so it deploys free anywhere. SQLite storage (DATABASE_PATH),
Brevo email via BREVO_API_KEY, web-push subscriptions stored honestly.
"""
import os, json, re, sqlite3, hashlib, hmac, secrets, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timezone, timedelta
from ai_engine import classify, similarity, risk_score, assistant_reply, SLA_HOURS

ROOT = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("DATABASE_PATH", os.path.join(ROOT, "resolveradar.db"))
ADMIN_EMAILS = {e.strip().lower() for e in os.environ.get("ADMIN_EMAILS","").split(",") if e.strip()}
NOW = lambda: datetime.now(timezone.utc)
ISO = lambda d: d.astimezone(timezone.utc).isoformat()

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL"); return c

def init():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT,email TEXT UNIQUE,
      pass_hash TEXT,role TEXT DEFAULT 'user',created_at TEXT);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER,expires TEXT);
    CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY,user_id INTEGER,title TEXT,description TEXT,
      category TEXT,priority TEXT,status TEXT DEFAULT 'New',team TEXT,sentiment TEXT,confidence INTEGER,
      source TEXT DEFAULT 'web',created_at TEXT,updated_at TEXT,solved_at TEXT,sla_deadline TEXT);
    CREATE TABLE IF NOT EXISTS comments(id INTEGER PRIMARY KEY,ticket_id INTEGER,user_id INTEGER,body TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS kb(id INTEGER PRIMARY KEY,title TEXT,body TEXT,tags TEXT,helpful INTEGER DEFAULT 0,
      deflections INTEGER DEFAULT 0,created_at TEXT);
    CREATE TABLE IF NOT EXISTS resets(email TEXT,code_hash TEXT,expires TEXT,used INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY,user_id INTEGER,title TEXT,body TEXT,
      is_read INTEGER DEFAULT 0,created_at TEXT);
    CREATE TABLE IF NOT EXISTS push_subs(id INTEGER PRIMARY KEY,user_id INTEGER,endpoint TEXT UNIQUE,sub_json TEXT);
    CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,actor TEXT,action TEXT,detail TEXT,created_at TEXT);
    """)
    if not c.execute("SELECT COUNT(*) FROM kb").fetchone()[0]:
        seed_kb = [
         ("Wi-Fi keeps dropping: 5-minute fix","Forget the network, restart the router for 30 seconds, rejoin, move closer to the access point, and update the wireless driver. If only one room fails, it is coverage, not your laptop.","wifi network internet drops"),
         ("Locked out / password reset","Use self-service reset, check Caps Lock, wait 15 minutes after repeated failures, and sync authenticator time automatically. Never share your password or MFA code.","password login locked mfa account"),
         ("Outlook not sending email","Test Outlook on the web. If web works, restart desktop Outlook, check Work Offline is off, and clear a stuck Outbox message with a large attachment.","outlook email mailbox sending"),
         ("Laptop running slow","Restart (not sleep), close heavy browser tabs, check storage above 15% free, install updates, and check Task Manager for one app using all CPU.","laptop slow performance freezes"),
         ("Printer offline","Check paper/toner, restart printer, remove and re-add it, and print a test page. Note the printer name on the label for support.","printer offline printing"),
         ("Suspicious email / phishing","Do not click. Report with the phishing button or forward to security. If you entered credentials, change your password immediately and raise a P1.","phishing spam suspicious security"),
        ]
        for t,b,tags in seed_kb:
            c.execute("INSERT INTO kb(title,body,tags,created_at) VALUES(?,?,?,?)",(t,b,tags,ISO(NOW())))
    # Documented demo accounts for showcase verification (change/disable in production)
    for name,email,pw,role in [("Demo User","demo@resolveradar.app","DemoUser2026!","user"),
                               ("Demo Agent","agent@resolveradar.app","DemoAgent2026!","agent")]:
        if not c.execute("SELECT 1 FROM users WHERE email=?",(email,)).fetchone():
            c.execute("INSERT INTO users(name,email,pass_hash,role,created_at) VALUES(?,?,?,?,?)",
                      (name,email,hash_pw(pw),role,ISO(NOW())))
    c.commit(); c.close()

def hash_pw(pw):
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex()
    return f"{salt}${h}"
def check_pw(pw, stored):
    try:
        salt,h = stored.split("$")
        return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256",pw.encode(),bytes.fromhex(salt),200_000).hex(), h)
    except Exception: return False

def notify(c, user_id, title, body):
    c.execute("INSERT INTO notifications(user_id,title,body,created_at) VALUES(?,?,?,?)",
              (user_id,title,body,ISO(NOW())))

def send_email(to, subject, text):
    """Brevo transactional email. Returns honest status string; never personal mailbox."""
    key = os.environ.get("BREVO_API_KEY","").strip()
    sender = os.environ.get("BREVO_SENDER_EMAIL","").strip()
    if not key or not sender:
        return "not_configured"
    payload = json.dumps({"sender":{"name":"ResolveRadar","email":sender},
        "to":[{"email":to}],"subject":subject,"textContent":text}).encode()
    req = urllib.request.Request("https://api.brevo.com/v3/smtp/email", data=payload,
        headers={"api-key":key,"Content-Type":"application/json","Accept":"application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return "sent" if r.status in (200,201) else f"failed_{r.status}"
    except Exception:
        return "failed"

class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send_json(self, code, obj, cookie=None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("X-Content-Type-Options","nosniff")
        if cookie: self.send_header("Set-Cookie",cookie)
        self.end_headers(); self.wfile.write(body)
    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try: return json.loads(self.rfile.read(n) or b"{}")
        except Exception: return {}
    def user(self, c):
        ck = SimpleCookie(self.headers.get("Cookie",""))
        if "rr_session" not in ck: return None
        row = c.execute("""SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id
                           WHERE s.token=? AND s.expires>?""",
                        (ck["rr_session"].value, ISO(NOW()))).fetchone()
        return dict(row) if row else None
    def session_cookie(self, c, uid):
        tok = secrets.token_urlsafe(32)
        c.execute("INSERT INTO sessions VALUES(?,?,?)",(tok,uid,ISO(NOW()+timedelta(days=30))))
        secure = "; Secure" if os.environ.get("SECURE_COOKIES")=="1" else ""
        return f"rr_session={tok}; HttpOnly; Path=/; Max-Age=2592000; SameSite=Lax{secure}"

    def do_GET(self):
        p = urlparse(self.path).path
        if p.startswith("/api/"): return self.api_get(p)
        # SPA routes: /, /signup, /signin, /forgot, /app ...
        static = {"/styles.css":"text/css","/app.js":"text/javascript","/sw.js":"text/javascript",
                  "/manifest.webmanifest":"application/manifest+json","/logo.svg":"image/svg+xml"}
        name = static.get(p)
        path = os.path.join(ROOT,"static", p.lstrip("/") if name else "index.html")
        if not os.path.isfile(path): return self.send_json(404,{"error":"Not found"})
        data = open(path,"rb").read()
        self.send_response(200)
        self.send_header("Content-Type", name or "text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers(); self.wfile.write(data)

    def api_get(self,p):
        c = db(); u = self.user(c)
        try:
            if p=="/api/health":
                return self.send_json(200,{"ok":True,"app":"ResolveRadar","database":"sqlite",
                    "email_configured":bool(os.environ.get("BREVO_API_KEY")),
                    "users":c.execute("SELECT COUNT(*) FROM users").fetchone()[0]})
            if p=="/api/me":
                if not u: return self.send_json(401,{"error":"Not signed in"})
                return self.send_json(200,{"id":u["id"],"name":u["name"],"email":u["email"],"role":u["role"]})
            if p=="/api/stats":
                rows=[dict(r) for r in c.execute("SELECT * FROM tickets")]
                open_rows=[r for r in rows if r["status"] not in ("Solved","Closed")]
                risks=[risk_score(r) for r in open_rows]
                kb=c.execute("SELECT COALESCE(SUM(deflections),0),COALESCE(SUM(helpful),0),COUNT(*) FROM kb").fetchone()
                solved=[r for r in rows if r["solved_at"]]
                mttr=None
                if solved:
                    hrs=[(datetime.fromisoformat(r["solved_at"])-datetime.fromisoformat(r["created_at"])).total_seconds()/3600 for r in solved]
                    mttr=round(sum(hrs)/len(hrs),1)
                return self.send_json(200,{"tickets":len(rows),"open":len(open_rows),
                  "solved":len(solved),"users":c.execute("SELECT COUNT(*) FROM users").fetchone()[0],
                  "at_risk":sum(1 for x in risks if x>=70),"watch":sum(1 for x in risks if 40<=x<70),
                  "kb_articles":kb[2],"kb_deflections":kb[0],"kb_helpful":kb[1],"mttr_hours":mttr,
                  "by_priority":{k:sum(1 for r in open_rows if r["priority"]==k) for k in SLA_HOURS},
                  "by_category":{k:sum(1 for r in rows if r["category"]==k) for k in sorted({r["category"] for r in rows})}})
            if p=="/api/kb":
                q=(parse_qs(urlparse(self.path).query).get("q",[""])[0]).strip().lower()
                rows=[dict(r) for r in c.execute("SELECT * FROM kb ORDER BY helpful DESC")]
                if q:
                    scored=[]
                    for a in rows:
                        hay=(a["title"]+" "+a["body"]+" "+(a["tags"] or "")).lower()
                        score=similarity(q,hay)
                        # Exact phrase / tag hits are strong matches even when
                        # the article body is long and cosine similarity is low.
                        if q in hay: score=max(score,0.5)
                        if score>=0.08: scored.append((score,a))
                    rows=[a for _,a in sorted(scored,key=lambda x:-x[0])]
                return self.send_json(200,{"articles":rows,"query":q,"count":len(rows)})
            if p=="/api/tickets":
                if not u: return self.send_json(401,{"error":"Sign in first"})
                if u["role"] in ("agent","admin"):
                    rows=[dict(r) for r in c.execute("SELECT t.*,u.name owner FROM tickets t JOIN users u ON u.id=t.user_id ORDER BY t.id DESC")]
                else:
                    rows=[dict(r) for r in c.execute("SELECT t.*,u.name owner FROM tickets t JOIN users u ON u.id=t.user_id WHERE t.user_id=? ORDER BY t.id DESC",(u["id"],))]
                for r in rows: r["risk"]=risk_score(r)
                rows.sort(key=lambda r:-r["risk"])
                # major-incident cluster: 3+ open similar tickets
                clusters=[]
                open_rows=[r for r in rows if r["status"] not in ("Solved","Closed")]
                for r in open_rows:
                    grp=[x["id"] for x in open_rows if similarity(r["title"]+" "+r["description"],x["title"]+" "+x["description"])>0.45]
                    if len(grp)>=3 and sorted(grp) not in clusters: clusters.append(sorted(grp))
                return self.send_json(200,{"tickets":rows,"major_incident_clusters":clusters})
            if p=="/api/notifications":
                if not u: return self.send_json(401,{"error":"Sign in first"})
                rows=[dict(r) for r in c.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 30",(u["id"],))]
                return self.send_json(200,{"notifications":rows})
            return self.send_json(404,{"error":"Not found"})
        finally: c.close()

    def do_POST(self):
        p = urlparse(self.path).path; d = self.body(); c = db(); u = self.user(c)
        try:
            if p=="/api/signup":
                name=(d.get("name") or "").strip(); email=(d.get("email") or "").strip().lower(); pw=d.get("password") or ""
                if not name or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$",email):
                    return self.send_json(400,{"error":"Enter your name and a valid email."})
                if len(pw)<8: return self.send_json(400,{"error":"Password must be at least 8 characters."})
                if c.execute("SELECT 1 FROM users WHERE email=?",(email,)).fetchone():
                    return self.send_json(409,{"error":"Already registered. Please sign in.","already_registered":True})
                role="admin" if email in ADMIN_EMAILS else "user"
                cur=c.execute("INSERT INTO users(name,email,pass_hash,role,created_at) VALUES(?,?,?,?,?)",
                              (name,email,hash_pw(pw),role,ISO(NOW())))
                cookie=self.session_cookie(c,cur.lastrowid); c.commit()
                return self.send_json(201,{"ok":True,"role":role},cookie)
            if p=="/api/signin":
                email=(d.get("email") or "").strip().lower(); pw=d.get("password") or ""
                if not email or not pw:
                    return self.send_json(400,{"error":"Please enter your email and password."})
                row=c.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
                if not row or not check_pw(pw,row["pass_hash"]):
                    return self.send_json(401,{"error":"Email or password is incorrect."})
                cookie=self.session_cookie(c,row["id"]); c.commit()
                return self.send_json(200,{"ok":True,"name":row["name"],"role":row["role"]},cookie)
            if p=="/api/signout":
                ck=SimpleCookie(self.headers.get("Cookie",""))
                if "rr_session" in ck: c.execute("DELETE FROM sessions WHERE token=?",(ck["rr_session"].value,))
                c.commit()
                return self.send_json(200,{"ok":True},"rr_session=; HttpOnly; Path=/; Max-Age=0")
            if p=="/api/forgot":
                email=(d.get("email") or "").strip().lower()
                if not email:
                    return self.send_json(400,{"error":"Please enter your registered email."})
                if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$",email):
                    return self.send_json(400,{"error":"Please enter a valid email address."})
                row=c.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
                status="not_registered"
                if row:
                    code=f"{secrets.randbelow(900000)+100000}"
                    c.execute("INSERT INTO resets VALUES(?,?,?,0)",
                              (email,hashlib.sha256(code.encode()).hexdigest(),ISO(NOW()+timedelta(minutes=20))))
                    c.commit()
                    status=send_email(email,"ResolveRadar password reset code",
                        f"Your ResolveRadar reset code is {code}. It expires in 20 minutes.")
                    notify(c,row["id"],"Password reset requested",
                           "A reset code was requested. Email delivery: "+status); c.commit()
                # Do not reveal whether email exists beyond honest delivery state for own account flow
                return self.send_json(200,{"ok":True,"delivery":status if row else "if_registered_code_sent",
                    "message":"If that email is registered, a reset code has been sent."})
            if p=="/api/reset":
                email=(d.get("email") or "").strip().lower(); code=(d.get("code") or "").strip(); pw=d.get("password") or ""
                if not email or not code or not pw:
                    return self.send_json(400,{"error":"Please enter your email, reset code and new password."})
                if len(pw)<8: return self.send_json(400,{"error":"Password must be at least 8 characters."})
                row=c.execute("""SELECT rowid,* FROM resets WHERE email=? AND used=0 AND expires>?
                                 ORDER BY rowid DESC""",(email,ISO(NOW()))).fetchone()
                if not row or not hmac.compare_digest(hashlib.sha256(code.encode()).hexdigest(),row["code_hash"]):
                    return self.send_json(400,{"error":"Code is incorrect or expired."})
                c.execute("UPDATE resets SET used=1 WHERE rowid=?",(row["rowid"],))
                c.execute("UPDATE users SET pass_hash=? WHERE email=?",(hash_pw(pw),email)); c.commit()
                return self.send_json(200,{"ok":True})
            if p=="/api/triage":
                text=(d.get("text") or "").strip()
                if len(text)<5: return self.send_json(400,{"error":"Describe the issue in a few words."})
                kb=[dict(r) for r in c.execute("SELECT * FROM kb")]
                return self.send_json(200,assistant_reply(text,kb))
            if p=="/api/kb/helpful":
                c.execute("UPDATE kb SET helpful=helpful+1 WHERE id=?",(d.get("id"),)); c.commit()
                return self.send_json(200,{"ok":True})
            if p=="/api/kb/deflected":
                c.execute("UPDATE kb SET deflections=deflections+1 WHERE id=?",(d.get("id"),)); c.commit()
                return self.send_json(200,{"ok":True,"message":"Glad that fixed it — no ticket needed."})
            if not u: return self.send_json(401,{"error":"Sign in first"})
            if p=="/api/tickets":
                title=(d.get("title") or "").strip(); desc=(d.get("description") or "").strip()
                source=d.get("source") if d.get("source") in ("web","voice","chat") else "web"
                if len(title)<4 or len(desc)<10:
                    return self.send_json(400,{"error":"Give a short title and describe the problem (10+ characters)."})
                cl=classify(title+" "+desc)
                # duplicate guard
                for r in c.execute("SELECT * FROM tickets WHERE user_id=? AND status NOT IN ('Solved','Closed')",(u["id"],)):
                    if similarity(title+" "+desc, r["title"]+" "+r["description"])>0.72 and not d.get("confirm_different"):
                        return self.send_json(409,{"error":"Similar open ticket already exists.",
                            "duplicate_id":r["id"],"duplicate_title":r["title"]})
                created=NOW(); deadline=created+timedelta(hours=cl["sla_hours"])
                cur=c.execute("""INSERT INTO tickets(user_id,title,description,category,priority,team,sentiment,
                    confidence,source,created_at,updated_at,sla_deadline) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (u["id"],title,desc,cl["category"],cl["priority"],cl["assigned_team"],cl["sentiment"],
                     cl["confidence"],source,ISO(created),ISO(created),ISO(deadline)))
                notify(c,u["id"],f"Ticket #{cur.lastrowid} created",
                       f"{cl['priority']} · {cl['category']} · {cl['assigned_team']} · SLA {cl['sla_hours']}h")
                c.commit()
                email_status=send_email(u["email"],f"ResolveRadar ticket #{cur.lastrowid} created",
                    f"{title}\nPriority {cl['priority']}, team {cl['assigned_team']}, SLA deadline {ISO(deadline)}")
                return self.send_json(201,{"ok":True,"id":cur.lastrowid,"classification":cl,
                    "sla_deadline":ISO(deadline),"email_delivery":email_status})
            m=re.match(r"^/api/tickets/(\d+)/(status|comment)$",p)
            if m:
                tid=int(m.group(1))
                t=c.execute("SELECT * FROM tickets WHERE id=?",(tid,)).fetchone()
                if not t: return self.send_json(404,{"error":"Ticket not found"})
                if m.group(2)=="comment":
                    if u["role"] not in ("agent","admin") and t["user_id"]!=u["id"]:
                        return self.send_json(403,{"error":"Not your ticket"})
                    body=(d.get("body") or "").strip()
                    if not body: return self.send_json(400,{"error":"Write a comment first."})
                    c.execute("INSERT INTO comments(ticket_id,user_id,body,created_at) VALUES(?,?,?,?)",
                              (tid,u["id"],body,ISO(NOW()))); c.commit()
                    return self.send_json(201,{"ok":True})
                status=d.get("status")
                if status not in ("New","Triaging","In Progress","Waiting","Solved","Closed"):
                    return self.send_json(400,{"error":"Unknown status"})
                if status in ("Solved","Closed") and u["role"] not in ("agent","admin"):
                    return self.send_json(403,{"error":"Only an agent or admin can solve tickets."})
                if status=="New" and t["status"] in ("Solved","Closed") and t["user_id"]!=u["id"] and u["role"] not in ("agent","admin"):
                    return self.send_json(403,{"error":"Only the owner or an agent can reopen."})
                solved=ISO(NOW()) if status=="Solved" else t["solved_at"]
                c.execute("UPDATE tickets SET status=?,updated_at=?,solved_at=? WHERE id=?",
                          (status,ISO(NOW()),solved,tid))
                owner=c.execute("SELECT * FROM users WHERE id=?",(t["user_id"],)).fetchone()
                notify(c,t["user_id"],f"Ticket #{tid} {status}",t["title"]); c.commit()
                email_status=send_email(owner["email"],f"ResolveRadar ticket #{tid} {status}",t["title"])
                # self-heal: solved ticket becomes draft KB article (admin/agent only, once)
                kb_created=False
                if status=="Solved" and d.get("create_kb"):
                    title=f"Fix: {t['title']}"[:120]
                    if not c.execute("SELECT 1 FROM kb WHERE title=?",(title,)).fetchone():
                        c.execute("INSERT INTO kb(title,body,tags,created_at) VALUES(?,?,?,?)",
                          (title,f"Problem: {t['description']}\nCategory: {t['category']}. Solved by {u['name']}.",
                           t["category"].lower(),ISO(NOW()))); c.commit(); kb_created=True
                return self.send_json(200,{"ok":True,"status":status,"email_delivery":email_status,"kb_created":kb_created})
            if p=="/api/push/subscribe":
                sub=d.get("subscription") or {}; endpoint=sub.get("endpoint","")
                if not endpoint: return self.send_json(400,{"error":"No push subscription received."})
                c.execute("INSERT OR REPLACE INTO push_subs(user_id,endpoint,sub_json) VALUES(?,?,?)",
                          (u["id"],endpoint,json.dumps(sub))); c.commit()
                return self.send_json(200,{"ok":True,"push":"subscribed",
                    "note":"Subscription stored. Push sending needs VAPID keys configured on the server."})
            if p=="/api/notifications/read":
                c.execute("UPDATE notifications SET is_read=1 WHERE user_id=?",(u["id"],)); c.commit()
                return self.send_json(200,{"ok":True})
            return self.send_json(404,{"error":"Not found"})
        finally: c.close()

if __name__=="__main__":
    init()
    port=int(os.environ.get("PORT","8000"))
    print(f"ResolveRadar on {port} © 2026 Faris Ali Javed")
    ThreadingHTTPServer(("0.0.0.0",port),H).serve_forever()
