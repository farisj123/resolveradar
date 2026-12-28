import json,pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
class LogoTest(unittest.TestCase):
 def test_professional_logo_wired(self):
  logo=ROOT/"static/logo.svg"; self.assertTrue(logo.is_file())
  svg=logo.read_text(); self.assertIn("ResolveRadar logo",svg); self.assertIn("Faris Ali Javed",svg); self.assertNotIn("<script",svg.lower())
  html=(ROOT/"static/index.html").read_text(); self.assertIn("/logo.svg",html); self.assertIn('rel="icon"',html)
  manifest=json.loads((ROOT/"static/manifest.webmanifest").read_text()); self.assertEqual(manifest["icons"][0]["src"],"/logo.svg")
if __name__=="__main__": unittest.main()
