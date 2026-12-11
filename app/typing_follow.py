"""Windows keyboard activity and a small, silent typing animation."""
import ctypes
import sys
import time
from ctypes import wintypes

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen


class RawDevice(ctypes.Structure):
    _fields_ = [('page', wintypes.USHORT), ('usage', wintypes.USHORT),
                ('flags', wintypes.DWORD), ('window', wintypes.HWND)]


class RawHeader(ctypes.Structure):
    _fields_ = [('kind', wintypes.DWORD), ('size', wintypes.DWORD),
                ('device', wintypes.HANDLE), ('parameter', wintypes.WPARAM)]


class KeyboardActivity:
    """Translate live make/break packets into transient visual key states."""

    def __init__(self):
        self.window = 0
        self.api = ctypes.WinDLL('user32', use_last_error=True) if sys.platform == 'win32' else None
        if self.api:
            self.api.RegisterRawInputDevices.argtypes = (ctypes.POINTER(RawDevice), wintypes.UINT, wintypes.UINT)
            self.api.RegisterRawInputDevices.restype = wintypes.BOOL
            self.api.GetRawInputData.argtypes = (wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p,
                                                ctypes.POINTER(wintypes.UINT), wintypes.UINT)
            self.api.GetRawInputData.restype = wintypes.UINT

    def watch(self, window):
        if not self.api or window == self.window:
            return
        device = RawDevice(1, 6, 0x100 if window else 1, window or None)
        if self.api.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(device)):
            self.window = window

    def event(self, handle):
        header_size = ctypes.sizeof(RawHeader)
        packet = ctypes.create_string_buffer(header_size + 16)
        size = wintypes.UINT(ctypes.sizeof(packet))
        count = self.api.GetRawInputData(handle, 0x10000003, packet, ctypes.byref(size), header_size)
        if count != ctypes.sizeof(packet) or RawHeader.from_buffer(packet).kind != 1:
            return None
        flags = ctypes.c_ushort.from_buffer(packet, header_size + 2).value
        vk = ctypes.c_ushort.from_buffer(packet, header_size + 6).value
        scan = ctypes.c_ushort.from_buffer(packet, header_size).value
        if vk in (0, 255):
            return None
        if vk == 16:
            vk = 161 if scan == 54 else 160
        elif vk in (17, 18):
            vk = (162 if vk == 17 else 164) + bool(flags & 2)
        label = key_label(vk, scan, flags)
        identity = (112,0,0) if vk == 112 else (vk,scan,flags & 6)
        return identity, label, not bool(flags & 1)


ROWS = ('QWERTYUIOP', 'ASDFGHJKL', 'ZXCVBNM')
SPECIAL = {8:'Bksp',9:'Tab',13:'Enter',19:'Pause',20:'Caps',27:'Esc',32:'Space',
           33:'PgUp',34:'PgDn',35:'End',36:'Home',37:'←',38:'↑',39:'→',40:'↓',
           44:'PrtSc',45:'Ins',46:'Del',91:'L Win',92:'R Win',144:'Num',145:'ScrLk',
           160:'L Shift',161:'R Shift',162:'L Ctrl',163:'R Ctrl',164:'L Alt',165:'R Alt'}


def key_label(vk, scan, flags):
    if 65 <= vk <= 90 or 48 <= vk <= 57:
        return chr(vk)
    if 112 <= vk <= 135:
        return f'F{vk - 111}'
    if 96 <= vk <= 105:
        return f'Num {vk - 96}'
    if vk == 13 and flags & 2:
        return 'Num Enter'
    if vk in SPECIAL:
        return SPECIAL[vk]
    name = ctypes.create_unicode_buffer(32)
    ctypes.windll.user32.GetKeyNameTextW((scan << 16) | (int(bool(flags & 2)) << 24), name, len(name))
    return name.value or f'VK {vk:02X}'


def cap_position(label):
    for row, letters in enumerate(ROWS):
        if label in tuple(letters):
            return ((letters.index(label) - (len(letters)-1)/2)*13.1, 8+row*11)
    return (0,42) if label=='Space' else (0,3)


class TypingMotion:
    HOLD = 0.85
    RELEASE = 0.20

    def __init__(self, pet):
        self.pet = pet
        self.input = KeyboardActivity()
        self.idle_frame = None
        self.last = None
        self.taps = [None, None]
        self.hand = 1
        self.down = {}
        self.flash = {}
        self.targets = [(-35, 8), (35, 8)]
        self.fingers = [None, None]
        self.timer = QTimer(pet)
        self.timer.setInterval(25)
        self.timer.timeout.connect(self.advance)
        self.help_down = False
        self.help_timer = QTimer(pet)
        self.help_timer.setInterval(25)
        self.help_timer.timeout.connect(self.check_help_key)

    def check_help_key(self):
        # Some Windows help handlers consume the F1 make packet. Only mirror
        # an observed change in its physical down state.
        pressed = bool(self.input.api.GetAsyncKeyState(112) & 0x8000)
        if pressed != self.help_down:
            self.help_down = pressed
            if self.available():
                self.apply_key((112,0,0),'F1',pressed,time.monotonic())

    def sync(self):
        pet = self.pet
        enabled = self.input.api and pet.isVisible() and pet.settings.get('typing_follow', True)
        self.input.watch(int(pet.winId()) if enabled else 0)
        if enabled and self.input.window and not self.help_timer.isActive():
            self.help_down = bool(self.input.api.GetAsyncKeyState(112) & 0x8000)
            self.help_timer.start()
        if not enabled:
            self.help_timer.stop()
            self.clear()
        pet.update()

    def clear(self):
        self.timer.stop()
        self.down.clear()
        self.flash.clear()
        self.last = None
        self.taps = [None, None]

    def available(self):
        pet = self.pet
        dock = getattr(pet, 'edge_dock', None)
        return (self.input.window and pet.isVisible() and pet.settings.get('typing_follow', True)
                and pet.settings.get('character', 'builtin') == 'builtin'
                and not (dock and (dock.active or dock.amount > 0.))
                and not (pet.dragging or pet.walking or pet.throwing)
                and pet.gate.state in ('idle', 'reaction')
                and getattr(pet, 'mode', 'idle') in ('idle', 'reaction'))

    def showing(self):
        return self.available() and (self.pet.mode == 'idle' or self.last is not None
                                     or self.pet.current.get('id') == 'work02')

    def native_input(self, handle):
        if not self.available():
            return
        event = self.input.event(handle)
        if event:
            self.apply_key(*event, time.monotonic())

    def apply_key(self, identity, label, pressed, now):
        if pressed:
            if identity in self.down:
                return
            self.down[identity] = label
            self.flash[label] = now + .09
            x, y = cap_position(label)
            self.hand = int(x > 0) if x else 1-self.hand
            self.targets[self.hand] = (x, y)
            self.fingers[self.hand] = label
            self.taps[self.hand] = now
        elif self.down.pop(identity, None) is None:
            return
        self.last = now
        if not self.timer.isActive():
            self.timer.start()
        self.pet.update()

    def advance(self):
        now = time.monotonic()
        self.flash = {label:end for label,end in self.flash.items() if end > now}
        if not self.available() or (not self.down and (self.last is None or now-self.last >= self.HOLD+self.RELEASE)):
            self.clear()
        self.pet.update()

    def pose(self, now, animated):
        if self.last is None:
            return 0., (0., 0.)
        age = 0 if self.down else now - self.last
        amount = 1. - min(1., max(0., (age - self.HOLD) / self.RELEASE))
        held = set(self.down.values())
        strikes = tuple(1. if self.fingers[i] in held else
                        max(0., 1.-(now-tap)/.09) if tap is not None else 0.
                        for i,tap in enumerate(self.taps))
        return (amount if animated else 1.0 if age < self.HOLD else 0.), strikes


def paint_keyboard(painter, canvas, motion, now, animated):
    """Draw the keyboard and two paws within the existing character canvas."""
    posture, strikes = motion.pose(now, animated)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(canvas.center().x(), canvas.top() + canvas.height() * .765)
    scale = min(canvas.width(), canvas.height()) / 256
    painter.scale(scale, scale)

    def rounded(x, y, width, height, radius, brush, outline='transparent', pen=1.0):
        painter.setPen(QPen(QColor(outline), pen) if outline != 'transparent' else Qt.PenStyle.NoPen)
        painter.setBrush(brush if isinstance(brush, QLinearGradient) else QColor(brush))
        painter.drawRoundedRect(QRectF(x, y, width, height), radius, radius)

    rounded(-72, 7, 144, 48, 9, '#48405f')
    shell = QLinearGradient(0, 3, 0, 50)
    shell.setColorAt(0, QColor('#f7f0ff'))
    shell.setColorAt(1, QColor('#b2a3d9'))
    rounded(-72, 3, 144, 48, 8, shell, '#584b76', 1.4)

    font = QFont('Segoe UI')
    font.setPixelSize(9)
    font.setWeight(QFont.Weight.DemiBold)
    painter.setFont(font)
    held = set(motion.down.values())
    lit = held | {label for label,end in motion.flash.items() if end > now}
    for row, letters in enumerate(ROWS):
        for column, letter in enumerate(letters):
            key = QColor('#82def1' if letter in held else '#b9edf6' if letter in lit else '#fcf8ff')
            x = (column - len(letters) / 2) * 13.1 + .65
            y = 8 + row * 11
            rounded(x, y, 11.8, 9.8, 2, key, '#827298', .55)
            painter.setPen(QColor('#302444'))
            painter.drawText(QRectF(x, y - .15, 11.8, 9.8), Qt.AlignmentFlag.AlignCenter, letter)
    rounded(-23, 42, 46, 5, 2, '#82def1' if 'Space' in lit else '#f1e9ff', '#827298', .55)
    for index, direction in enumerate((-1, 1)):
        press = strikes[index] if animated else 0.
        target_x, target_y = motion.targets[index]
        x = direction*41*(1-press) + target_x*press
        y = -15 + (target_y + 2)*press + 2*posture
        sleeve = QPen(QColor('#6a5a88'), 13, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(sleeve)
        painter.drawLine(round(direction * 34), -17, round(x), round(y + 2))
        sleeve.setColor(QColor('#dfd7f5'))
        sleeve.setWidth(11)
        painter.setPen(sleeve)
        painter.drawLine(round(direction * 34), -17, round(x), round(y + 2))
        painter.save()
        painter.translate(x, y)
        painter.rotate(direction * (21 - 9 * posture))
        rounded(-8, -8, 16, 16, 5, '#dfd7f5', '#6a5a88')
        rounded(-7, -1, 14, 13, 6, '#ffebea', '#8b7097', .9)
        rounded(-3.5, 4, 6, 2, 1, '#f5cfdc')
        painter.restore()
    extra = sorted(lit.difference(set(''.join(ROWS)) | {'Space'}))
    if extra:
        label = ' + '.join(extra)
        width = min(244, painter.fontMetrics().horizontalAdvance(label)+12)
        rounded(-width/2,-15,width,15,5,'#d0f4ff','#68547e')
        painter.setPen(QColor('#302444'))
        painter.drawText(QRectF(-width/2,-15,width,15),Qt.AlignmentFlag.AlignCenter,label)
    painter.restore()

