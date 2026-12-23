import sys, cv2
from imgio import imread, imwrite   # 中文路徑也能讀寫
# usage: gridview.py page.png x y w h out.png scale step
p, x, y, w, h, out, sc, step = sys.argv[1], *map(int, sys.argv[2:6]), sys.argv[6], float(sys.argv[7]), int(sys.argv[8])
im = imread(p)[:, :, :3]
crop = im[y:y+h, x:x+w].copy()
for gx in range(0, w, step):
    cv2.line(crop, (gx, 0), (gx, h-1), (0, 255, 255) if gx % (step*5) else (0, 0, 255), 1)
    cv2.putText(crop, str(gx), (gx+2, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45/sc if sc < 1 else 0.45, (0, 0, 255), max(1, int(1/sc)))
for gy in range(0, h, step):
    cv2.line(crop, (0, gy), (w-1, gy), (0, 255, 255) if gy % (step*5) else (0, 0, 255), 1)
    cv2.putText(crop, str(gy), (2, gy-3), cv2.FONT_HERSHEY_SIMPLEX, 0.45/sc if sc < 1 else 0.45, (0, 0, 255), max(1, int(1/sc)))
crop = cv2.resize(crop, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA if sc < 1 else cv2.INTER_CUBIC)
imwrite(out, crop)
