import math
import numpy as np, cv2
def boundary_angle(g, verbose=False):
    m = (g < 200).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3,3),np.uint8))
    h, w = m.shape
    has = m.any(axis=0)
    xs = np.nonzero(has)[0]
    top = m.argmax(axis=0)[xs].astype(np.float64)
    bot = (h - 1 - m[::-1].argmax(axis=0))[xs].astype(np.float64)
    hasr = m.any(axis=1); ys = np.nonzero(hasr)[0]
    lef = m.argmax(axis=1)[ys].astype(np.float64)
    rig = (w - 1 - m[:, ::-1].argmax(axis=1))[ys].astype(np.float64)
    def conc(vals):
        v = np.round(vals).astype(np.int64); v -= v.min()
        c = np.bincount(v); return float((c.astype(np.float64)**2).sum())
    def score(deg):
        t = math.tan(math.radians(deg))
        # horizontal edges: y - x*t ; vertical edges: x + y*t
        return conc(top - xs*t) + conc(bot - xs*t) + 0.5*(conc(lef + ys*t) + conc(rig + ys*t))
    grid = np.arange(-4, 4.0001, 0.02)
    best = max(grid, key=score)
    fine = np.arange(best-0.03, best+0.03001, 0.002)
    best = max(fine, key=score)
    return float(best)
