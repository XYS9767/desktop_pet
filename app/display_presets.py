"""Persist only the display options owned by scene presets."""
import json

from desktop_core import atomic_json

KEYS = ('character_visible', 'bubble', 'typing_follow', 'edge_docking',
        'bubble_mode', 'on_top', 'mouse_through')
LABELS = {'current': '原显示设置', 'office': '办公', 'recording': '录屏', 'demo': '演示'}
PRESETS = {
    'office': {'character_visible': True, 'bubble': True, 'typing_follow': True,
               'edge_docking': True, 'mouse_through': False},
    'recording': {'character_visible': False, 'bubble': False},
    'demo': {'character_visible': True, 'bubble': True, 'typing_follow': False,
             'edge_docking': False, 'bubble_mode': 'mini', 'mouse_through': True},
}


class DisplayPresets:
    def __init__(self, pet, path):
        self.pet = pet
        self.path = path
        self.selected = 'current'
        self.previous = {}
        try:
            state = json.loads(path.read_text(encoding='utf-8'))
            before = state['previous']
            mode = state['selected']
            valid = set(before) == set(KEYS) and all(
                before[k] in ('auto', 'mini', 'minimal') if k == 'bubble_mode'
                else type(before[k]) is bool for k in KEYS)
            if mode in PRESETS and valid:
                self.selected, self.previous = mode, before
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def select(self, mode):
        if mode == self.selected:
            return
        if mode not in LABELS:
            raise ValueError('未知的显示预设。')
        current = {key: self.pet.settings[key] for key in KEYS}
        before = self.previous or current
        target = dict(before, **PRESETS.get(mode, {}))
        next_state = before if mode != 'current' else {}
        self.pet.apply_settings(target)
        try:
            atomic_json(self.path, dict(selected=mode, previous=next_state))
        except OSError:
            self.pet.apply_settings(current)
            raise
        self.previous, self.selected = next_state, mode
