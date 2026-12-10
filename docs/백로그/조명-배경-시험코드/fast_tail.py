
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
