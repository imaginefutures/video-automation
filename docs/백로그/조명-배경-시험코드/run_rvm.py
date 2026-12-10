import torch,cv2,numpy as np,sys,time
src,out=sys.argv[1:3]; ds=float(sys.argv[3]) if len(sys.argv)>3 else 0.5
dev='mps'
model=torch.jit.load('rvm/rvm_resnet50_fp32.torchscript',map_location=dev).eval()
cap=cv2.VideoCapture(src); rec=[None]*4; res=[]; t0=time.time()
with torch.no_grad():
    while True:
        ok,fr=cap.read()
        if not ok: break
        x=torch.from_numpy(cv2.cvtColor(fr,cv2.COLOR_BGR2RGB)).permute(2,0,1)[None].float().div(255).to(dev)
        fgr,pha,*rec=model(x,*rec,ds)
        res.append((pha[0,0].clamp(0,1).cpu().numpy()*255).astype(np.uint8))
np.save(out,np.stack(res)); print(len(res),time.time()-t0)
