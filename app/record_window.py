"""Enumerate explicit top-level capture candidates. Never fall back to desktop capture."""
import ctypes as c
from ctypes import wintypes as w
import os

def identity(hwnd):
    u=c.windll.user32
    h=w.HWND(hwnd)
    pid=w.DWORD()
    u.GetWindowThreadProcessId(h,c.byref(pid))
    if not pid.value or not u.IsWindowVisible(h) or u.IsIconic(h):return None
    r=w.RECT()
    if not u.GetClientRect(h,c.byref(r)) or r.right<2 or r.bottom<2:return None
    return (pid.value,r.right,r.bottom)

def windows():
    result=[]
    u=c.windll.user32
    proto=c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    @proto
    def visit(hwnd,_):
        info=identity(hwnd)
        if info and info[0]!=os.getpid():
            title=c.create_unicode_buffer(512)
            if u.GetWindowTextW(w.HWND(hwnd),title,len(title)):
                result.append((title.value,hwnd,info))
        return True
    u.EnumWindows(visit,0)
    return result
