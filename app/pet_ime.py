from ctypes import WinDLL,byref,create_unicode_buffer
from ctypes import wintypes as w
def ime_status(hwnd=None):
    # Ask the target's default IME window. Unresponsive/unsupported hosts yield no badge.
    u=WinDLL('user32');imm=WinDLL('imm32')
    u.GetForegroundWindow.restype=w.HWND
    hwnd=hwnd or u.GetForegroundWindow()
    if not hwnd:return None
    tid=u.GetWindowThreadProcessId(w.HWND(hwnd),None);u.GetKeyboardLayout.restype=w.HKL
    hkl=u.GetKeyboardLayout(tid)
    lang=hkl & 0xffff
    if lang & 1023 == 9:return hwnd,'英'
    if lang & 1023 != 4:return None
    imm.ImmGetDefaultIMEWnd.restype=w.HWND
    target=imm.ImmGetDefaultIMEWnd(w.HWND(hwnd))
    if not target:return None
    from ctypes import c_size_t
    def query(op):
        val=c_size_t()
        ok=u.SendMessageTimeoutW(w.HWND(target),0x283,op,0,2,40,byref(val))
        return val.value if ok else None
    opened=query(5)
    if opened is None:return None
    mode=query(1) if opened else 0
    return (hwnd,'中' if mode&1 else '英') if mode is not None else None
