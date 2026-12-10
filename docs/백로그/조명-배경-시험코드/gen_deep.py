import sys, base64, os
os.chdir("/private/tmp/claude-501/s/457489993256/scratchpad/relight")
sys.path.insert(0, "/Users/jiho-mac/Projects/video-automation/scripts")
import common, requests
from concurrent.futures import ThreadPoolExecutor
common.load_env(); key=os.environ["GEMINI_API_KEY"]
ref=base64.b64encode(open("refframe.jpg","rb").read()).decode()
P=("Create a new empty photograph of a deep, cozy orange home-studio room, in the same warm orange style and color palette as the reference photo "
   "(use the reference only for its style and the feeling of a real lived-in room; do NOT copy its people, hat, captions or any text). "
   "The camera is at seated eye height looking straight ahead. The room must have strong depth with clearly separate layers: "
   "(1) a few blurred leaves of a plant at the very edge of the frame as foreground, "
   "(2) in the middle distance on the left a wooden bookshelf and a side wall receding in perspective toward the back, a paper pendant lamp hanging from the ceiling, "
   "(3) on the right a long white desk or sideboard with small objects and a lamp, running away from the camera, "
   "(4) far in the back, about five meters away, an orange wall with many framed posters, and a doorway or window showing a glimpse of another bright room. "
   "Visible ceiling edge and floor line give perspective. Shallow depth of field: the middle distance is sharpest, the far wall is slightly soft, the foreground leaves are blurred. "
   "Warm sunlight streaks, photorealistic, cinematic. The center of the image behind the camera subject must be fairly clear (no object in the exact center). "
   "No people, no text, no logos, no letters anywhere.")
def one(k):
    body={"contents":[{"parts":[{"text":P},{"inlineData":{"mimeType":"image/jpeg","data":ref}}]}],
          "generationConfig":{"responseModalities":["IMAGE"],"imageConfig":{"aspectRatio":"16:9","imageSize":"2K"}}}
    r=requests.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-2.1:generateContent",headers={"x-goog-api-key":key},json=body,timeout=240)
    if r.status_code!=200: return f"{k}: {r.status_code} {r.text[:200]}"
    for c in r.json().get("candidates",[]):
        for p in c.get("content",{}).get("parts",[]):
            d=p.get("inlineData") or p.get("inline_data")
            if d: open(f"set/deep{k}.jpg","wb").write(base64.b64decode(d["data"])); return f"{k}: ok"
    return f"{k}: none"
with ThreadPoolExecutor(3) as ex: print(list(ex.map(one,range(3))))
import cv2, numpy as np
ims=[cv2.resize(cv2.imread(f'set/deep{k}.jpg'),(800,450)) for k in range(3) if os.path.exists(f'set/deep{k}.jpg')]
cv2.imwrite('deep_cmp.jpg',np.vstack(ims))
