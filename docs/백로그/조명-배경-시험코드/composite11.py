import cv2, numpy as np, subprocess, sys, os, time
SRC,PLATE,MATTES,OUT=sys.argv[1:5]; BLUR=float(sys.argv[5]) if len(sys.argv)>5 else 7
cap=cv2.VideoCapture(SRC); W,H,fps,n=int(cap.get(3)),int(cap.get(4)),cap.get(5),int(cap.get(7))
pl=cv2.imread(PLATE); ph,pw=pl.shape[:2]; ch=int(pw*H/W)
if ch<=ph: oy=int((ph-ch)*0.35); pl=pl[oy:oy+ch]
else: cw=int(ph*W/H); ox=(pw-cw)//2; pl=pl[:,ox:ox+cw]
plate=cv2.resize(pl,(W,H),interpolation=cv2.INTER_AREA).astype(np.float32)/255
raw=np.load(MATTES)
y=np.arange(H,dtype=np.float32)[:,None]/H; x=np.arange(W,dtype=np.float32)[None,:]/W
bg=cv2.GaussianBlur(cv2.GaussianBlur(plate,(0,0),BLUR),(0,0),BLUR*0.5)
tint=np.array([0.84,0.94,1.08],np.float32)
gx=np.clip((x-0.30)/0.40,0,1); gx=gx*gx*(3-2*gx)
FLAT=os.environ.get('FLAT')=='1'
lightmap=((0.95+0*gx) if FLAT else (0.84+0.24*gx))[...,None]*np.ones((H,1,1),np.float32)
warmadd=(0.5 if FLAT else gx[...,None])*np.array([0.0,0.018,0.05],np.float32)*np.ones((H,1,1),np.float32)
wrapbg=cv2.resize(cv2.GaussianBlur(cv2.resize(bg,(W//4,H//4)),(0,0),6),(W,H))
p=subprocess.Popen(["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","bgr24","-s",f"{W}x{H}","-r",f"{fps}","-i","-","-c:v","libx264","-crf","16","-pix_fmt","yuv420p",OUT+"_v.mp4"],stdin=subprocess.PIPE)
def gf(I,p,r,eps):
    k=(2*r+1,2*r+1); bx=lambda z: cv2.boxFilter(z,-1,k)
    mI,mp=bx(I),bx(p); a=(bx(I*p)-mI*mp)/(bx(I*I)-mI*mI+eps); b=mp-a*mI
    return bx(a)*I+bx(b)
prevres=None; prev=None; t0=time.time()
for i in range(n):
    ok,fr=cap.read()
    if not ok: break
    m=cv2.resize(raw[min(i,len(raw)-1)],(W,H),interpolation=cv2.INTER_LINEAR).astype(np.float32)/255
    if prev is not None: m=0.6*m+0.4*prev
    prev=m
    f=fr.astype(np.float32)/255
    gray=cv2.cvtColor(fr,cv2.COLOR_BGR2GRAY).astype(np.float32)/255
    hs,ws=H//2,W//2
    q=gf(cv2.resize(gray,(ws,hs)),cv2.resize(m,(ws,hs)),3,5e-5)
    q=cv2.resize(np.clip(q,0,1),(W,H),interpolation=cv2.INTER_CUBIC)
    m=np.clip((q-0.47)/0.10,0,1)
    # 이어폰·줄 구제: 마스크 주변(≈25px)에서 주변보다 밝은 흰색 가는 물체를 사람으로 더함
    hsv=cv2.cvtColor(fr,cv2.COLOR_BGR2HSV); Vc=hsv[...,2].astype(np.float32)/255; Sc=hsv[...,1].astype(np.float32)/255
    th=Vc-cv2.blur(Vc,(41,41))
    near=cv2.dilate((m>0.5).astype(np.uint8),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(51,51)))
    near2=cv2.dilate((m>0.5).astype(np.uint8),cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(161,161)))
    strong=((th>0.07)&(Vc>0.50)&(Sc<0.80)&(near>0)).astype(np.uint8)
    weak=((th>0.025)&(Vc>0.42))&(near2>0)
    weak=weak.astype(np.uint8)
    # 히스테리시스: 강한 조각과 이어진 약한 픽셀까지 확장
    seed=cv2.dilate(strong,np.ones((3,3),np.uint8))
    cand=((weak>0)|(strong>0)).astype(np.uint8)
    nl,lab,st,_=cv2.connectedComponentsWithStats(cand,connectivity=8)
    hit=np.unique(lab[seed>0]); hit=hit[hit>0]
    grown=np.isin(lab,hit).astype(np.uint8)
    # 끊긴 줄 잇기: 세로로 긴 닫힘
    grown=cv2.morphologyEx(grown,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_RECT,(3,17)))
    grown=cv2.morphologyEx(grown,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
    thick=cv2.morphologyEx(grown,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9)))
    grown=grown&(1-thick)
    grown=np.maximum(grown,strong)
    nl,lab,st,_=cv2.connectedComponentsWithStats(grown)
    keep=np.zeros_like(grown)
    for j in range(1,nl):
        if st[j,4]>=12: keep[lab==j]=1
    res=cv2.GaussianBlur(cv2.dilate(keep,np.ones((5,5),np.uint8)).astype(np.float32),(0,0),0.6)
    wr=(m>0.5).sum(1); ys=np.where(wr>0)[0]
    if len(ys):
        t=ys[0]; hw=np.median(wr[t:t+200]); big=np.where((wr>1.4*hw)&(np.arange(H)>t+100))[0]
        sh=int(big[0]) if len(big) else H
        res[sh:]=0
    if prevres is not None: res=np.clip(0.55*res+0.45*prevres,0,1)
    prevres=res
    res=np.clip((res-0.25)/0.5,0,1)
    m=np.maximum(m,res)
    mm=cv2.GaussianBlur(m,(0,0),0.5)[...,None]
    h,w=H//2,W//2
    core=cv2.erode((m>0.95).astype(np.float32),np.ones((9,9),np.uint8))
    cs=cv2.resize(core,(w,h)); fs=cv2.resize(f,(w,h))
    num=cv2.GaussianBlur(fs*cs[...,None],(0,0),7); den=cv2.GaussianBlur(cs,(0,0),7)[...,None]
    fill=cv2.resize(num/np.maximum(den,1e-3),(W,H))
    eb=(np.clip(1-np.abs(cv2.GaussianBlur(m,(0,0),2.2)*2-1),0,1)**0.7)[...,None]
    f=f*(1-0.4*eb)+fill*0.4*eb
    person=np.clip(f*tint*0.94*lightmap+warmadd,0,1)
    edge=np.clip(1-np.abs(cv2.GaussianBlur(m,(0,0),2)*2-1),0,1)[...,None]
    person=person*(1-0.2*edge)+wrapbg*0.2*edge
    nz=(np.random.randn(H,W,1).astype(np.float32)*0.018+np.random.randn(H,W,3).astype(np.float32)*0.008)
    out=person*mm+(bg+nz)*(1-mm)
    p.stdin.write((np.clip(out,0,1)*255).astype(np.uint8).tobytes())
    if i==n//2: cv2.imwrite(OUT+"_still.jpg",(np.clip(out,0,1)*255).astype(np.uint8))
p.stdin.close(); p.wait()
subprocess.run(["ffmpeg","-v","error","-y","-i",OUT+"_v.mp4","-i",SRC,"-map","0:v","-map","1:a?","-c:v","copy","-c:a","copy",OUT+".mp4"],check=True)
os.remove(OUT+"_v.mp4"); print("done",n,f"{time.time()-t0:.0f}s")
