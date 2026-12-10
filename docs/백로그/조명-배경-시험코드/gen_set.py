import sys, base64, os, json
sys.path.insert(0, "/Users/jiho-mac/Projects/video-automation/scripts")
import common, requests
from concurrent.futures import ThreadPoolExecutor
common.load_env()
key = os.environ.get("GEMINI_API_KEY")
print("key set:", bool(key))
if not key: sys.exit(1)
img = base64.b64encode(open("set/frame.jpg","rb").read()).decode()
P = ("Edit this photo. Keep the exact camera angle, framing, the microphone with its boom arm on the left, the laptop at the bottom, "
     "and the navy blue perforated panel strip at the bottom. REMOVE the person completely (nobody in frame, no chair). "
     "Replace the beige wall with a cozy warm studio set: a saturated orange wall with framed posters, wooden bookshelves with plants and objects, "
     "a warm table lamp and a paper lantern lamp glowing, afternoon sunlight streaks. Strong depth: shelves and plants at different distances, "
     "background gently out of focus with soft warm bokeh, photographic, natural.")
def one(k):
    body={"contents":[{"parts":[{"text":P},{"inlineData":{"mimeType":"image/jpeg","data":img}}]}],
          "generationConfig":{"responseModalities":["IMAGE"],"imageConfig":{"aspectRatio":"16:9","imageSize":"2K"}}}
    r=requests.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-2.1:generateContent",headers={"x-goog-api-key":key},json=body,timeout=180)
    if r.status_code!=200: return f"{k}: {r.status_code} {r.text[:200]}"
    for c in r.json().get("candidates",[]):
        for p in c.get("content",{}).get("parts",[]):
            d=p.get("inlineData") or p.get("inline_data")
            if d:
                open(f"set/set{k}.jpg","wb").write(base64.b64decode(d["data"])); return f"{k}: ok"
    return f"{k}: no image"
with ThreadPoolExecutor(3) as ex: print(list(ex.map(one,range(3))))
