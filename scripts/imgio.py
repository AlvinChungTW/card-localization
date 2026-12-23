# -*- coding: utf-8 -*-
"""中文（非 ASCII）路徑也能讀寫的影像 I/O。cv2.imread／imwrite 在 Windows 遇到中文路徑會失敗（imwrite 甚至不報錯、不寫檔）。"""
import os
import numpy as np, cv2


def imread(path, flags=cv2.IMREAD_COLOR):
    """同 cv2.imread（BGR）；檔案不存在時回傳 None"""
    if not os.path.isfile(path):
        return None
    return cv2.imdecode(np.fromfile(path, np.uint8), flags)


def imwrite(path, img, params=()):
    """同 cv2.imwrite；副檔名決定格式"""
    ok, buf = cv2.imencode(os.path.splitext(path)[1] or '.png', img, list(params))
    if ok:
        buf.tofile(path)
    return ok
