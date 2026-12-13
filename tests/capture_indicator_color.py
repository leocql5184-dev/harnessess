"""Capture the live, hovered Windows indicator and read its displayed pixels."""
import ctypes as C
from ctypes import wintypes as W
import json
from pathlib import Path
import sys
import time
from PIL import ImageGrab


def capture(folder, expected):
    u = C.windll.user32
    u.SetProcessDpiAwarenessContext(C.c_void_p(-4))
    u.FindWindowW.argtypes = [W.LPCWSTR, W.LPCWSTR]
    u.FindWindowW.restype = W.HWND
    u.GetWindowRect.argtypes = [W.HWND, C.POINTER(W.RECT)]
    u.IsWindowVisible.argtypes = [W.HWND]
    def rect(name):
        hwnd = u.FindWindowW(None, "harnessess " + name)
        r = W.RECT()
        if hwnd and u.IsWindowVisible(hwnd) and u.GetWindowRect(hwnd, C.byref(r)):
            return r.left, r.top, r.right, r.bottom
    saved = W.POINT()
    u.GetCursorPos(C.byref(saved))
    folder.mkdir(parents=True,exist_ok=True)
    try:
        until = time.monotonic()+12
        while time.monotonic() < until:
            dot=rect("indicator")
            if not dot:
                time.sleep(.15); continue
            x,y=(dot[0]+dot[2])//2,(dot[1]+dot[3])//2
            u.SetCursorPos(x,y); time.sleep(.2)
            tip=rect("activity")
            if not tip or rect("indicator")!=dot: continue
            box=(min(dot[0]-18,tip[0]-12),min(tip[1],dot[1])-8,max(tip[2]+12,dot[2]+155),dot[3]+12)
            image=ImageGrab.grab(box,include_layered_windows=True,all_screens=True).convert("RGB")
            color=bytes(image.getpixel((x-box[0],y-box[1]))).hex().upper()
            trace=dict(center_rgb=color,center_in_image=[x-box[0],y-box[1]],dot=dot,tip=tip,
                       gap_px=dot[1]-tip[3],expected=expected)
            image.save(folder/"hover.png")
            (folder/"pixels.json").write_text(json.dumps(trace,indent=2)+"\n",encoding="utf8")
            if expected=="observe" or color==expected:
                print(json.dumps(trace));return
        raise SystemExit("Requested hover/color was not observed. Inspect the last original frame.")
    finally:
        u.SetCursorPos(saved.x,saved.y)


if __name__=="__main__":
    capture(Path(sys.argv[1]),sys.argv[2])
