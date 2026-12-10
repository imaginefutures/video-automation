import os
os.chdir("/private/tmp/claude-501/s/457489993256/scratchpad/relight")
s = open('composite6r3.py').read()
setup = s[:s.index("prev=None; t0=time.time()")]
setup = setup.replace('raw=np.load("out2/mattes_rvm.npy")', 'raw=None')
extra = "\n".join(s.split("\n")[74:77]) + "\n"
open('relight_fast.py', 'w').write(setup + extra + open('fast_tail.py').read())
print("ok")
