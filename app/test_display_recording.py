import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QProcess

from desktop_recording import DesktopRecording, capture_arguments
from display_presets import DisplayPresets, KEYS


class SceneTests(unittest.TestCase):
    def test_scene_round_trip_and_reload_keep_other_settings(self):
        settings = dict.fromkeys(KEYS, True)
        settings.update(bubble_mode='minimal', token_chart_range='day')
        initial = settings.copy()
        pet = SimpleNamespace(settings=settings, apply_settings=settings.update)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'presets.json'
            presets = DisplayPresets(pet, path)
            presets.select('recording')
            self.assertFalse(settings['character_visible'] or settings['bubble'])
            presets = DisplayPresets(pet, path)
            self.assertEqual(presets.selected, 'recording')
            presets.select('demo')
            self.assertEqual(settings['bubble_mode'], 'mini')
            self.assertFalse(settings['typing_follow'])
            presets.select('current')
            self.assertEqual(settings, initial)
            path.write_text(json.dumps(dict(selected='recording', previous={})), encoding='utf-8')
            self.assertEqual(DisplayPresets(pet, path).selected, 'current')


class RecordingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.target = Path(self.folder.name)/'录像.mp4'
        self.recording = DesktopRecording(None)
        self.completed = []
        self.recording.completed.connect(lambda file,error:self.completed.append((file,error)))

    def prepare(self):
        with patch('desktop_recording.capture_executable',return_value='ffmpeg.exe'), \
             patch('desktop_recording.monitor_rect',return_value=(-1280,0,1280,720)):
            self.recording.start('test',self.target)
        self.recording.delay.stop()

    def test_arguments_capture_one_display_without_audio(self):
        args = capture_arguments((-1280, 10, 1280, 720), self.target)
        self.assertEqual(args[args.index('-offset_x')+1], '-1280')
        self.assertEqual(args[args.index('-video_size')+1], '1280x720')
        self.assertIn('-an', args)
        self.assertIn('-n', args)

    def test_success_failure_and_duplicate_request(self):
        self.prepare()
        with self.assertRaises(ValueError):
            self.recording.start('test', self.target)
        self.recording.partial.write_bytes(b'fixture')
        from unittest.mock import MagicMock
        self.recording.audio=MagicMock(error='')
        self.recording.audio.mux_args.return_value=[]
        with patch.object(self.recording.mux,'start'):
            self.recording._finished(0, QProcess.ExitStatus.NormalExit)
        self.recording.mixed.write_bytes(b'fixture')
        self.assertFalse(self.target.exists())
        with patch.object(self.recording.verifier,'readAllStandardOutput',return_value=b'0, 0, 0, 1, 10, checksum\n1, 0, 0, 1, 10, checksum'):
            self.recording._verified(0,QProcess.ExitStatus.NormalExit)
        self.assertEqual(self.completed[-1], (str(self.target), ''))
        self.assertEqual(self.target.read_bytes(), b'fixture')
        self.target.unlink()
        self.prepare()
        self.recording.partial.write_bytes(b'recovery fixture')
        self.recording._finished(1, QProcess.ExitStatus.NormalExit)
        self.assertFalse(self.target.exists())
        self.assertIn(str(self.recording.partial), self.completed[-1][1])

    def test_low_disk_space_leaves_recording_idle(self):
        usage = SimpleNamespace(free=1024)
        with patch('desktop_recording.capture_executable',return_value='ffmpeg.exe'), \
             patch('desktop_recording.shutil.disk_usage',return_value=usage):
            with self.assertRaisesRegex(ValueError, '空间不足'):
                self.recording.start('test', self.target)
        self.assertFalse(self.recording.active)

class RecordingTargetTests(unittest.TestCase):
    def test_scaled_region_clips_at_negative_monitor_edges(self):
        from PySide6.QtCore import QRect
        from record_region import physical_region
        self.assertEqual(physical_region(QRect(-10,10,110,80),QRect(-800,0,800,600),
                                        (-1200,0,1200,900)),(-1200,15,150,120))
        with self.assertRaises(ValueError):
            physical_region(QRect(900,0,50,50),QRect(0,0,800,600),(0,0,1200,900))

    def test_missing_window_never_falls_back_to_desktop(self):
        app=QCoreApplication.instance() or QCoreApplication([])
        rec=DesktopRecording(None)
        with tempfile.TemporaryDirectory() as folder, patch('desktop_recording.capture_executable',return_value='ffmpeg'), patch('record_window.identity',return_value=None):
            with self.assertRaises(ValueError):rec.start(None,Path(folder)/'x.mp4',window=(123,(1,50,50)))
            self.assertFalse(rec.active)

@unittest.skipUnless(__import__('sys').platform=='win32','Windows WASAPI')
class AudioSelectionTests(unittest.TestCase):
    def test_loopback_is_always_selected_and_mic_is_opt_in(self):
        from record_audio import AudioCapture
        with patch('record_audio.pa.PyAudio') as factory, patch.object(AudioCapture,'add') as add:
            engine=factory.return_value
            engine.get_default_wasapi_loopback.return_value='speakers'
            engine.get_host_api_info_by_type.return_value={'defaultInputDevice':4}
            engine.get_device_info_by_index.return_value='mic'
            AudioCapture(Path('test'),False,True).close()
            self.assertEqual([c.args[1:] for c in add.call_args_list],[('system','speakers')])
            engine.get_device_info_by_index.assert_not_called()
            add.reset_mock()
            AudioCapture(Path('test'),True,True).close()
            self.assertEqual([c.args[1:] for c in add.call_args_list],[('system','speakers'),('mic','mic')])
