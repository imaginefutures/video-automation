import sys, base64, os
sys.path.insert(0, "/Users/jiho-mac/Projects/video-automation/scripts")
import common, requests
from concurrent.futures import ThreadPoolExecutor
common.load_env(); key=os.environ["GEMINI_API_KEY"]
img=base64.b64encode(open("set/clean0.jpg","rb").read()).decode()
P=("Edit this photo. Remove the wooden desk completely. The room behind it continues straight down to the bottom edge of the frame: "
   "the wall, the wooden bookshelves with books, objects and plants, and lower cabinets continue naturally down to the bottom of the image, "
   "like a straight-on view of a cozy orange studio wall. Nothing in the foreground, no desk, no table, no furniture in front, no people. "
   "Keep the upper part of the image, lamps, posters and warm light exactly the same. Photographic, same depth of field.")
def one(k):
    body={"contents":[{"parts":[{"text":P},{"inlineData":{"mimeType":"image/jpeg","data":img}}]}],
          "generationConfig":{"responseModalities":["IMAGE"],"imageConfig":{"aspectRatio":"16:9","imageSize":"2K"}}}
    r=requests.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-2.1:generateContent",headers={"x-goog-api-key":key},json=body,timeout=180)
    if r.status_code!=200: return f"{k}: {r.status_code}"
    for c in r.json().get("candidates",[]):
        for p in c.get("content",{}).get("parts",[]):
            d=p.get("inlineData") or p.get("inline_data")
            if d: open(f"set/wall{k}.jpg","wb").write(base64.b64decode(d["data"])); return f"{k}: ok"
    return f"{k}: none"
with ThreadPoolExecutor(3) as ex: print(list(ex.map(one,range(3))))
