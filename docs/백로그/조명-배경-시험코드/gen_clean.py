import sys, base64, os
sys.path.insert(0, "/Users/jiho-mac/Projects/video-automation/scripts")
import common, requests
from concurrent.futures import ThreadPoolExecutor
common.load_env(); key=os.environ["GEMINI_API_KEY"]
img=base64.b64encode(open("set/desk0.jpg","rb").read()).decode()
P=("Edit this photo. Remove the microphone, its boom arm and its cable completely, and remove the laptop completely. "
   "Fill in what would be behind them: the bookshelves, plants and wall continue naturally, and the wooden desk surface is empty and continuous. "
   "Keep everything else exactly the same: camera angle, shelves, posters, lamps, desk edge height. No people.")
def one(k):
    body={"contents":[{"parts":[{"text":P},{"inlineData":{"mimeType":"image/jpeg","data":img}}]}],
          "generationConfig":{"responseModalities":["IMAGE"],"imageConfig":{"aspectRatio":"16:9","imageSize":"2K"}}}
    r=requests.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-2.1:generateContent",headers={"x-goog-api-key":key},json=body,timeout=180)
    if r.status_code!=200: return f"{k}: {r.status_code}"
    for c in r.json().get("candidates",[]):
        for p in c.get("content",{}).get("parts",[]):
            d=p.get("inlineData") or p.get("inline_data")
            if d: open(f"set/clean{k}.jpg","wb").write(base64.b64decode(d["data"])); return f"{k}: ok"
    return f"{k}: none"
with ThreadPoolExecutor(3) as ex: print(list(ex.map(one,range(3))))
