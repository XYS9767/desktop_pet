"""Regression checks for the built-in dragon's strictly input-driven keyboard."""
import ctypes
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from PySide6.QtCore import QObject, QCoreApplication
from typing_follow import KeyboardActivity, RawHeader, TypingMotion, key_label


@unittest.skipUnless(sys.platform == 'win32', 'Windows Raw Input')
class TypingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.owner = QObject()
        self.motion = TypingMotion(self.owner)
        self.owner.update = Mock()

    def test_keyboard_yields_to_edge_dock_and_its_reveal_transition(self):
        pet = self.owner
        pet.isVisible = lambda: True
        pet.settings = {}
        pet.dragging = pet.walking = pet.throwing = False
        pet.gate = SimpleNamespace(state='idle')
        pet.mode = 'idle'
        self.motion.input.window = 1
        for side in ('left', 'right'):
            with self.subTest(side=side):
                pet.edge_dock = SimpleNamespace(active=False, amount=0.)
                self.assertTrue(self.motion.showing())
                self.motion.apply_key(65, 'A', True, 10)
                pet.edge_dock.active = True
                self.assertFalse(self.motion.showing())
                self.motion.advance()
                self.assertFalse(self.motion.down)
                pet.edge_dock.amount = 1.
                self.assertFalse(self.motion.showing())
                pet.edge_dock.amount = 0.
                self.assertFalse(self.motion.showing())
                pet.edge_dock.active = False
                pet.edge_dock.amount = .5
                self.assertFalse(self.motion.showing())
                pet.edge_dock.amount = 0.
                self.assertTrue(self.motion.showing())
                self.assertEqual(self.motion.pose(11, True)[1], (0., 0.))

    def test_press_release_mapping(self):
        header = ctypes.sizeof(RawHeader)
        api = KeyboardActivity()
        for vk in range(65,91):
            for flags in (0,1):
                def fill(handle, command, packet, size, header_size):
                    RawHeader.from_buffer(packet).kind = 1
                    ctypes.c_ushort.from_buffer(packet, header+6).value = vk
                    ctypes.c_ushort.from_buffer(packet, header+2).value = flags
                    return len(packet)
                api.api = SimpleNamespace(GetRawInputData=fill)
                identity,label,pressed = api.event(1)
                self.assertEqual((label,pressed),(chr(vk),not flags))
                self.motion.apply_key(identity,label,pressed,10)
                self.assertEqual(set(self.motion.down.values()), {label} if pressed else set())

    def test_no_spontaneous_presses_or_auto_repeat(self):
        m = self.motion
        m.available = lambda: True
        for _ in range(12):
            m.advance()
            self.assertEqual(m.pose(10,True)[1],(0.,0.))
            self.assertFalse(m.down or m.flash)
        m.apply_key(65,'A',True,10)
        first = m.taps[:]
        m.apply_key(65,'A',True,12)
        self.assertEqual(m.taps,first)
        self.assertEqual(m.pose(14,True)[1],(1.,0.))
        m.apply_key(65,'A',False,14)
        self.assertEqual(m.pose(14.1,True)[1],(0.,0.))
        self.assertEqual(key_label(112,59,0),'F1')

