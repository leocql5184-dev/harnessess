"""Record a fixed desktop crop and its actual cursor while the companion UIA trial runs."""
import ctypes
from ctypes import wintypes as w
from pathlib import Path
import sys
import time
from PIL import Image, ImageGrab


def main(output, stop, left, top, width, height, fixed=0):
    user = ctypes.windll.user32
    user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    # ImageGrab includes layered WinForms windows; capture the tooltip as displayed.
    gdi = ctypes.windll.gdi32
    class Cursor(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("flags", w.DWORD), ("icon", w.HANDLE), ("point", w.POINT)]
    class Header(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("width", w.LONG), ("height", w.LONG),
                    ("planes", w.WORD), ("bits", w.WORD), ("compression", w.DWORD),
                    ("rest", w.DWORD * 6)]
    gdi.CreateCompatibleDC.argtypes = [w.HDC]
    gdi.CreateCompatibleDC.restype = w.HDC
    gdi.CreateDIBSection.argtypes = [w.HDC, ctypes.POINTER(Header), w.UINT, ctypes.POINTER(ctypes.c_void_p), w.HANDLE, w.DWORD]
    gdi.CreateDIBSection.restype = w.HBITMAP
    gdi.SelectObject.argtypes = [w.HDC, w.HGDIOBJ]
    gdi.SelectObject.restype = w.HGDIOBJ
    gdi.DeleteObject.argtypes = [w.HGDIOBJ]
    gdi.DeleteDC.argtypes = [w.HDC]
    user.DrawIconEx.argtypes = [w.HDC, ctypes.c_int, ctypes.c_int, w.HANDLE, ctypes.c_int, ctypes.c_int, w.UINT, w.HBRUSH, w.UINT]
    user.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
    user.FindWindowW.restype = w.HWND
    user.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    user.IsWindowVisible.argtypes = [w.HWND]
    dc = gdi.CreateCompatibleDC(None)
    pixels = ctypes.c_void_p()
    header = Header(40, width, -height, 1, 32, 0)
    bitmap = gdi.CreateDIBSection(dc, ctypes.byref(header), 0, ctypes.byref(pixels), None, 0)
    old = gdi.SelectObject(dc, bitmap)
    frames, durations = [], []
    last = time.monotonic()
    started = last
    try:
        while not stop.exists() and time.monotonic()-started < 60:
            dot = user.FindWindowW(None, "harnessess indicator")
            rect = w.RECT()
            if not fixed and dot and user.IsWindowVisible(dot) and user.GetWindowRect(dot, ctypes.byref(rect)):
                left, top = rect.left-229, rect.top-58
            shot = ImageGrab.grab((left, top, left+width, top+height), include_layered_windows=True, all_screens=True)
            cursor = Cursor(ctypes.sizeof(Cursor))
            if user.GetCursorInfo(ctypes.byref(cursor)) and cursor.flags == 1:
                ctypes.memmove(pixels, shot.convert("RGB").tobytes("raw", "BGRX"), width*height*4)
                user.DrawIconEx(dc, cursor.point.x-left, cursor.point.y-top, cursor.icon, 0, 0, 0, None, 3)
                gdi.GdiFlush()
                shot = Image.frombytes("RGB", (width,height), ctypes.string_at(pixels,width*height*4), "raw", "BGRX")
            now = time.monotonic()
            if frames:
                durations.append(max(20, round((now-last)*1000)))
            frames.append(shot)
            last = now
            time.sleep(.09)
    finally:
        gdi.SelectObject(dc, old); gdi.DeleteObject(bitmap); gdi.DeleteDC(dc)
    if len(frames) < 3:
        raise RuntimeError("too few captured desktop frames")
    frames[0].save(output, save_all=True, append_images=frames[1:], duration=durations+[250], loop=0)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), *map(int, sys.argv[3:]))
