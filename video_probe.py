import json, os, urllib.request
def get(u, h):
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=40))
    except Exception as e:
        return {"hata": str(e)[:300]}
t = os.environ.get("TOGETHER_API_KEY", "")
r = get("https://api.together.xyz/v1/models", {"Authorization": f"Bearer {t}"})
if isinstance(r, list):
    for m in r:
        if m.get("type") in ("video",) or "video" in json.dumps(m).lower()[:400]:
            print("TOGETHER", m.get("id"), m.get("type"), json.dumps(m.get("pricing")))
else:
    print("TOGETHER", r)
g = os.environ.get("GEMINI_API_KEY", "")
r = get(f"https://generativelanguage.googleapis.com/v1beta/models?key={g}&pageSize=200", {})
for m in r.get("models", []):
    if "veo" in m["name"].lower():
        print("GEMINI", m["name"], m.get("supportedGenerationMethods"))
if "hata" in r: print("GEMINI", r)
