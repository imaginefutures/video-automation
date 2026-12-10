import cv2, numpy as np, subprocess, sys, os, time
SRC="clip10.mp4"; PLATE=sys.argv[1]; OUT=sys.argv[2]; BLUR=float(sys.argv[3]) if len(sys.argv)>3 else 7
YE=float(os.environ.get("YEDGE","0.795"))
cap=cv2.VideoCapture(SRC); W,H,fps,n=int(cap.get(3)),int(cap.get(4)),cap.get(5),int(cap.get(7))
plate=cv2.resize(cv2.imread(PLATE),(W,H),interpolation=cv2.INTER_AREA).astype(np.float32)/255
YOLD=float(os.environ.get("YOLD",YE))
if abs(YOLD-YE)>1e-4:   # 책상 뒤 모서리를 YOLD에서 YE로 옮김(벽은 늘리고 책상 면은 줄임)
    yo,yn=int(H*YOLD),int(H*YE)
    plate=np.vstack([cv2.resize(plate[:yo],(W,yn),interpolation=cv2.INTER_LINEAR),cv2.resize(plate[yo:],(W,H-yn),interpolation=cv2.INTER_AREA)])
raw=None
f0=cv2.resize(cv2.imread("set/frame.jpg"),(W,H)); f0f=f0.astype(np.float32)/255
y=np.arange(H,dtype=np.float32)[:,None]/H; x=np.arange(W,dtype=np.float32)[None,:]/W
ye=int(H*YE)
# --- 배경: 책상 뒤 모서리 위(벽·선반)만 흐리게, 책상은 또렷
pf=plate.copy()
if ye<H:
    k=H-ye; pf[ye:]=plate[ye-k:ye][::-1]
bl=cv2.GaussianBlur(cv2.GaussianBlur(pf,(0,0),BLUR),(0,0),BLUR*0.5)
desk=np.clip((y-YE+0.002)/0.004,0,1)*np.ones((1,W),np.float32)
bg=bl*(1-desk[...,None])+plate*desk[...,None]
# --- 마이크: 원본 픽셀을 어둡기로 오려냄(벽색 제거)
gray=cv2.cvtColor(f0,cv2.COLOR_BGR2GRAY).astype(np.float32)
box=((x<0.315)&(y>0.26)&(y<0.78)).astype(np.float32)
wallpx=f0f[(gray>150)&(box>0)]; wall=np.median(wallpx,axis=0); wg=float(np.median(gray[(gray>150)&(box>0)]))
a=np.clip((wg-gray-35)/(wg-125),0,1)*box
a=a*a*(3-2*a)
b=(a>0.5).astype(np.uint8); b=cv2.morphologyEx(b,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
nh,hl,hs,_=cv2.connectedComponentsWithStats(1-b)
for j in range(1,nh):
    if hs[j,4]<4000 and hs[j,0]>0 and hs[j,1]>0 and hs[j,0]+hs[j,2]<W and hs[j,1]+hs[j,3]<H: b[hl==j]=1
a=np.maximum(a,cv2.GaussianBlur(b.astype(np.float32),(0,0),0.8)*box)
a=cv2.GaussianBlur(a,(0,0),0.8)
mic_a=a[...,None]
mic_c=np.clip((f0f-(1-mic_a)*wall)/np.maximum(mic_a,0.25),0,1)
# --- 노트북: 원본 밝은 덩어리(좌표 안)
lx0,lx1,ly0=int(W*0.333),int(W*0.705),907
lm=np.zeros((H,W),np.uint8); lm[ly0:,lx0:lx1]=((gray[ly0:,lx0:lx1]>120)).astype(np.uint8)
lm=cv2.morphologyEx(lm,cv2.MORPH_CLOSE,np.ones((15,15),np.uint8))
nl,lab,st,_=cv2.connectedComponentsWithStats(lm); big=1+np.argmax(st[1:,4]); lm=(lab==big).astype(np.uint8)
cnt,_=cv2.findContours(lm,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE); filled=np.zeros_like(lm); cv2.drawContours(filled,cnt,-1,1,-1)
lap=cv2.GaussianBlur(cv2.erode(filled,np.ones((5,5),np.uint8)).astype(np.float32),(0,0),1.1)[...,None]
core=cv2.erode(filled,np.ones((11,11),np.uint8)).astype(np.float32)
cs=cv2.resize(core,(W//2,H//2)); fs=cv2.resize(f0f,(W//2,H//2))
num=cv2.GaussianBlur(fs*cs[...,None],(0,0),6); den=cv2.GaussianBlur(cs,(0,0),6)[...,None]
fillc=cv2.resize(num/np.maximum(den,1e-3),(W,H))
cb=cv2.GaussianBlur(core,(0,0),2)[...,None]
lap_src=f0f*cb+fillc*(1-cb)
lgx=np.clip((x-0.33)/0.38,0,1)
llight=(0.80+0.20*lgx)[...,None]*np.ones((H,1,1),np.float32)
lap_c=np.clip(lap_src*np.array([0.86,0.94,1.06],np.float32)*0.90*llight+lgx[...,None]*np.array([0,0.012,0.035],np.float32),0,1)
lap=cv2.GaussianBlur(cv2.erode(filled,np.ones((7,7),np.uint8)).astype(np.float32),(0,0),1.3)[...,None]
ytop=907/H
vg=(1.04-0.16*np.clip((y-ytop)/(1-ytop),0,1))[...,None]*np.ones((1,W,1),np.float32)   # 위 밝고 아래 어둡게
rim=np.clip(1-(y-ytop-0.002)/0.006,0,1)[...,None]*np.ones((1,W,1),np.float32)*0.05      # 위쪽 테두리 하이라이트
lap_c=np.clip(lap_c*vg+rim*np.array([0.6,0.85,1.0],np.float32),0,1)
up=4
fu=np.zeros_like(filled); fu[:-up]=filled[up:]; ext=np.maximum(filled,fu)
lap_c=np.where(filled[...,None]>0,lap_c,np.roll(lap_c,-up,axis=0))
lapu=np.zeros_like(lap); lapu[:-5]=lap[5:]; lap=np.maximum(lap,lapu)
filled=ext
sh=cv2.GaussianBlur(np.roll(filled.astype(np.float32),10,axis=0),(0,0),22)*0.38
bg=bg*(1-(sh*desk)[...,None])
tw=np.clip(1-np.abs((x-0.55)/0.20),0,1); tw=tw*tw*(3-2*tw)
ts=np.clip(1-(y-YE)/0.05,0,1)*np.clip((y-YE)/0.004,0,1)
bg=bg*(1-(0.34*tw*ts)[...,None])
tint=np.array([0.84,0.94,1.08],np.float32)
gx=np.clip((x-0.38)/0.34,0,1); gx=gx*gx*(3-2*gx)
hz=np.clip((y-0.6)/0.2,0,1); lightmap=((0.84+0.24*gx)*(1-hz)+1.04*hz)[...,None]
warmadd=gx[...,None]*np.array([0.0,0.018,0.05],np.float32)*np.ones((H,1,1),np.float32)
base=np.clip((y-(YE-0.11))/0.11,0,1); base=base*base*(3-2*base)
contact=(1-0.38*base*(np.clip((x-0.34)/0.03,0,1)*np.clip((0.715-x)/0.03,0,1)))[...,None]

zc=np.clip((x-0.34)/0.03,0,1)*np.clip((0.715-x)/0.03,0,1)      # 가운데 몸통 구간 1, 바깥 0
occ=(1-np.clip((y-YE+0.0015)/0.004,0,1)*zc)[...,None]  # 책상 뒤 모서리 아래는 사람이 가려짐
wrapbg=cv2.resize(cv2.GaussianBlur(cv2.resize(bg,(W//4,H//4)),(0,0),6),(W,H))

# ===================== GPU 경로: 디코드 → RVM → 합성 → 하드웨어 인코드 =====================
import torch, math, torch.nn.functional as F
dev = "mps"
def T(a):
    a = np.asarray(a, np.float32)
    if a.ndim == 2: a = a[..., None]
    return torch.from_numpy(np.ascontiguousarray(a)).permute(2, 0, 1)[None].to(dev)
_kc = {}
def gblur(x, s):
    k = int(2 * math.ceil(3 * s) + 1)
    key = (s, x.shape[1])
    if key not in _kc:
        t = torch.arange(k, dtype=torch.float32, device=dev) - k // 2
        g = torch.exp(-t * t / (2 * s * s)); g /= g.sum()
        _kc[key] = (g.view(1, 1, 1, k).repeat(x.shape[1], 1, 1, 1), g.view(1, 1, k, 1).repeat(x.shape[1], 1, 1, 1))
    gh, gv = _kc[key]; c = x.shape[1]; p = k // 2
    x = F.conv2d(F.pad(x, (p, p, 0, 0), mode="reflect"), gh, groups=c)
    return F.conv2d(F.pad(x, (0, 0, p, p), mode="reflect"), gv, groups=c)
def erode(x, k): return -F.max_pool2d(-x, k, 1, k // 2)
def rs(x, h, w): return F.interpolate(x, size=(h, w), mode="bilinear", align_corners=False)

bgT, tintT, lmT, waT, ctT, wbT = T(bg), T(tint.reshape(1, 1, 3)), T(lightmap), T(warmadd), T(contact), T(wrapbg)
micC, micA, lapC, lapA = T(mic_c), T(mic_a), T(lap_c), T(lap)
occT = T(occ)
RVM = os.environ.get("RVM_MODEL", "rvm/rvm_resnet50_fp32.torchscript")
DS = float(os.environ.get("RVM_DS", "0.5"))
model = torch.jit.load(RVM, map_location=dev).eval()
hh, ww = H // 2, W // 2
enc = ["-c:v", "h264_videotoolbox", "-b:v", os.environ.get("BITRATE", "20M")] if os.environ.get("HW", "1") == "1" else ["-c:v", "libx264", "-crf", "16"]
dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", SRC, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, bufsize=W * H * 3 * 4)
p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", f"{fps}", "-i", "-"] + enc + ["-pix_fmt", "yuv420p", OUT + "_v.mp4"], stdin=subprocess.PIPE)
rec = [None] * 4; prev = None; t0 = time.time(); fsz = W * H * 3
with torch.no_grad():
    for i in range(n):
        buf = dec.stdout.read(fsz)
        if len(buf) < fsz: break
        fb = torch.frombuffer(bytearray(buf), dtype=torch.uint8).view(H, W, 3).to(dev).permute(2, 0, 1)[None].float() / 255   # BGR
        pha, *rec = model(fb.flip(1), *rec, DS)[1:]
        pha = pha.clamp(0, 1)
        m = ((pha - 0.12) / 0.30).clamp(0, 1)
        if prev is not None: m = 0.6 * m + 0.4 * prev
        prev = m
        mm = gblur(erode(m, 3), 0.8)
        mh = rs(m, hh, ww); fh = rs(fb, hh, ww)
        cs = erode((mh > 0.95).float(), 5)
        q = lambda a: rs(a, hh // 2, ww // 2)
        num = gblur(q(fh * cs), 3.5); den = gblur(q(cs), 3.5)
        fill = rs(num / den.clamp(min=1e-3), H, W)
        eb = (1 - (rs(gblur(mh, 2.5), H, W) * 2 - 1).abs()).clamp(0, 1) ** 0.7
        f = fb * (1 - 0.85 * eb) + fill * 0.85 * eb
        person = (f * tintT * 0.94 * lmT + waT).clamp(0, 1) * ctT
        edge = (1 - (rs(gblur(mh, 1.5), H, W) * 2 - 1).abs()).clamp(0, 1)
        person = person * (1 - 0.65 * edge) + wbT * 0.65 * edge
        mm = mm * occT
        nz = torch.randn(1, 1, H, W, device=dev) * 0.018 + torch.randn(1, 3, H, W, device=dev) * 0.008
        out = person * mm + (bgT + nz) * (1 - mm)
        out = micC * micA + out * (1 - micA)
        out = lapC * lapA + out * (1 - lapA)
        u8 = (out.clamp(0, 1) * 255).round().to(torch.uint8)[0].permute(1, 2, 0).contiguous().cpu().numpy()
        p.stdin.write(u8.tobytes())
        if i == n // 2: cv2.imwrite(OUT + "_still.jpg", u8)
p.stdin.close(); p.wait(); dec.stdout.close(); dec.wait()
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", OUT + "_v.mp4", "-i", SRC, "-map", "0:v", "-map", "1:a?", "-c:v", "copy", "-c:a", "copy", OUT + ".mp4"], check=True)
os.remove(OUT + "_v.mp4"); print("done", n, f"{time.time()-t0:.0f}s")
