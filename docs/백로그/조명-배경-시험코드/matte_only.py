import sys, re
src=open("relight_v2.py").read()
a=src.index("def get_mattes"); b=src.index("def apply_preset")
import numpy as np, cv2, os, Vision, Quartz
exec(src[a:b])
get_mattes(sys.argv[1], sys.argv[2]); print("mattes done")
