import sys, cv2
sys.path.insert(0, __import__('os').path.dirname(__file__))
from skew import boundary_angle
from imgio import imread, imwrite   # 中文路徑也能讀寫
# usage: measure.py image x y w h [x y w h ...]
g = cv2.cvtColor(imread(sys.argv[1])[:, :, :3], cv2.COLOR_BGR2GRAY)
H, W = g.shape
v = list(map(int, sys.argv[2:]))
for k in range(0, len(v), 4):
    x, y, w, h = v[k:k+4]
    sub = g[max(y-15, 15):min(y+h+15, H-15), max(x-15, 15):min(x+w+15, W-15)]
    print((x, y, w, h), 'angle=%+.3f' % boundary_angle(sub))
