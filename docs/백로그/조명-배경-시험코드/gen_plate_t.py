import sys, base64, os
sys.path.insert(0, "/Users/jiho-mac/Projects/video-automation/scripts")
import common, requests
from concurrent.futures import ThreadPoolExecutor
common.load_env(); key=os.environ["GEMINI_API_KEY"]
img=base64.b64encode(open("tofu/f.jpg","rb").read()).decode()
P=("Edit this photo. Remove the person completely (nobody in frame). Replace the whole room (kitchen wall, clock, chairs, table, fridge) with a cozy warm studio room: "
   "a saturated orange wall with framed posters, wooden bookshelves with books, plants and a glowing paper lantern lamp, afternoon sunlight streaks. "
   "Portrait orientation, straight-on view, the shelves and wall continue to the bottom edge of the frame, nothing in the foreground, no furniture in front. "
   "Photographic, natural depth of field, background slightly out of focus.")
def one(k):
    body={"contents":[{"parts":[{"text":P},{"inlineData":{"mimeType":"image/jpeg","data":img}}]}],
          "generationConfig":{"responseModalities":["IMAGE"],"imageConfig":{"aspectRatio":"3:4","imageSize":"2K"}}}
    r=requests.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-2.1:generateContent",headers={"x-goog-api-key":key},json=body,timeout=180)
    if r.status_code!=200: return f"{k}: {r.status_code}"
    for c in r.json().get("candidates",[]):
        for p in c.get("content",{}).get("parts",[]):
            d=p.get("inlineData") or p.get("inline_data")
            if d: open(f"tofu/plate{k}.jpg","wb").write(base64.b64decode(d["data"])); return f"{k}: ok"
    return f"{k}: none"
with ThreadPoolExecutor(3) as ex: print(list(ex.map(one,range(3))))
