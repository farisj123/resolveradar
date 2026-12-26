import os, sys, json, tempfile, threading, unittest, urllib.request, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__),".."))
os.environ["DATABASE_PATH"]=tempfile.mktemp(suffix=".db")
import app
from ai_engine import classify, risk_score, similarity
from datetime import datetime, timezone, timedelta
from http.server import ThreadingHTTPServer

class AI(unittest.TestCase):
    def test_urgent_wifi_p1(self):
        c=classify("Urgent Wi-Fi down for whole team, cannot work, outage")
        self.assertEqual(c["category"],"Network & Wi-Fi"); self.assertIn(c["priority"],("P1","P2"))
    def test_password_category(self):
        self.assertEqual(classify("locked out, password reset, mfa")["category"],"Accounts & Access")
    def test_risk_rises_with_age(self):
        old={"priority":"P2","status":"New","sentiment":"Calm",
             "created_at":(datetime.now(timezone.utc)-timedelta(hours=7)).isoformat()}
        new=dict(old,created_at=datetime.now(timezone.utc).isoformat())
        self.assertGreater(risk_score(old),risk_score(new))
        self.assertEqual(risk_score(dict(old,status="Solved")),0)
    def test_similarity(self):
        self.assertGreater(similarity("wifi keeps dropping","wifi dropping again"),0.3)

class API(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.init()
        cls.srv=ThreadingHTTPServer(("127.0.0.1",0),app.H)
        cls.port=cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever,daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()
    def req(self,path,data=None,cookie=None):
        r=urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(data).encode() if data is not None else None,
            headers={"Content-Type":"application/json",**({"Cookie":cookie} if cookie else {})},
            method="POST" if data is not None else "GET")
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status,json.loads(resp.read()),resp.headers.get("Set-Cookie","")
        except urllib.error.HTTPError as e:
            return e.code,json.loads(e.read() or b"{}"),""
    def test_full_flow(self):
        s,d,_=self.req("/api/health"); self.assertTrue(d["ok"])
        s,d,ck=self.req("/api/signup",{"name":"Test","email":"t@example.com","password":"Password123"})
        self.assertEqual(s,201); cookie=ck.split(";")[0]
        s,d,_=self.req("/api/signup",{"name":"Test","email":"t@example.com","password":"Password123"})
        self.assertEqual(s,409); self.assertTrue(d["already_registered"])
        s,d,_=self.req("/api/signin",{"email":"","password":""})
        self.assertEqual(s,400)
        s,d,_=self.req("/api/triage",{"text":"urgent wifi down whole team cannot work"})
        self.assertEqual(d["classification"]["category"],"Network & Wi-Fi")
        s,d,_=self.req("/api/tickets",{"title":"Wi-Fi down","description":"Urgent wifi down, whole team cannot work","source":"voice"},cookie)
        self.assertEqual(s,201); tid=d["id"]
        s,d,_=self.req("/api/tickets",{"title":"Wi-Fi down","description":"Urgent wifi down, whole team cannot work"},cookie)
        self.assertEqual(s,409)  # duplicate guard
        s,d,_=self.req(f"/api/tickets/{tid}/status",{"status":"Solved"},cookie)
        self.assertEqual(s,403)  # user cannot solve
        s,d,ck2=self.req("/api/signin",{"email":"agent@resolveradar.app","password":"DemoAgent2026!"})
        self.assertEqual(s,200); agent=ck2.split(";")[0]
        s,d,_=self.req(f"/api/tickets/{tid}/status",{"status":"Solved","create_kb":True},agent)
        self.assertEqual(s,200); self.assertTrue(d["kb_created"])
        s,d,_=self.req("/api/stats"); self.assertGreaterEqual(d["solved"],1)
        s,d,_=self.req("/api/kb?q=wifi"); self.assertTrue(d["articles"])
        self.assertTrue(all("wifi" in (a["title"]+" "+a["body"]+" "+a["tags"]).lower()
                            or "wi-fi" in (a["title"]+" "+a["body"]+" "+a["tags"]).lower()
                            for a in d["articles"]))
        self.assertLess(len(d["articles"]),6)  # search filters, not just sorts
        s,d,_=self.req("/api/kb?q=zzzzqqqq"); self.assertEqual(d["articles"],[])
        s,d,_=self.req("/api/kb"); self.assertGreaterEqual(len(d["articles"]),6)
        s,d,_=self.req("/api/forgot",{"email":""}); self.assertEqual(s,400)
        self.assertIn("registered email",d["error"])
        s,d,_=self.req("/api/forgot",{"email":"not-an-email"}); self.assertEqual(s,400)
        s,d,_=self.req("/api/forgot",{"email":"t@example.com"}); self.assertTrue(d["ok"])
        s,d,_=self.req("/api/reset",{"email":"","code":"","password":""})
        self.assertEqual(s,400)
if __name__=="__main__": unittest.main()


class StaticFixes(unittest.TestCase):
    def read(self,*parts):
        with open(os.path.join(os.path.dirname(__file__),"..",*parts)) as f: return f.read()
    def test_frontend_fixes_present(self):
        js=self.read("static","app.js"); css=self.read("static","styles.css")
        self.assertIn("Please enter your registered email.",js)
        self.assertIn("setInterval(()=>{if(!document.hidden)stats()},15000)",js)
        self.assertIn("No matching fixes found",js)
        self.assertIn("addEventListener('input'",js)
        self.assertIn("#authbar{display:flex",css)
        self.assertIn(".auth-user{max-width:34vw",css)
        self.assertIn("flex-wrap:wrap",css)
