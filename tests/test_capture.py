import unittest
from types import SimpleNamespace
from unittest.mock import patch
from common import camera_modes, camera_rate, validate_controls
from pi_media import capture_command, usb_controls, camera_frames
from windows import win_media

class Capture(unittest.TestCase):
    def test_driver_ranges(self):
        opts="""[dshow] vcodec=mjpeg min s=1920x1080 fps=10 max s=1920x1080 fps=60.0002
        pixel_format=yuyv422 min s=1920x1080 fps=5 max s=1920x1080 fps=5"""
        modes=win_media.parse_options(opts+'\n'+opts)
        self.assertEqual(len(modes),2)
        self.assertEqual(modes[1]['rates'],[5])
        self.assertIn(59.94,modes[0]['rates'])
        self.assertIn(60,modes[0]['rates'])
        self.assertEqual(camera_rate(59.94),(60000,1001))
        self.assertEqual(camera_rate(29.97),(30000,1001))
        self.assertEqual(camera_rate(23.976),(24000,1001))
        self.assertEqual(camera_rate(7.5),(15,2))
        self.assertEqual(camera_modes([('raw',3840,2160,60),('raw',853,480,25)]),[])
        with patch.object(win_media,'ffmpeg',return_value='ffmpeg'):
            cmd=win_media.capture_command('dshow:1:USB Video',1920,1080,29.97,'mjpeg')
            self.assertIn('30000/1001',cmd)
            self.assertIn('mjpeg',cmd)
        self.assertIn('yuyv422',capture_command('/dev/video4',640,480,30,'YUYV'))

    def test_v4l2(self):
        data="""  auto_exposure 0x009a0901 (menu) : min=0 max=3 default=3 value=3
            1: Manual Mode
            3: Aperture Priority Mode
            exposure_time_absolute 0x009a0902 (int) : min=1 max=5000 step=1 default=10 value=50 flags=inactive
            focus_auto 0x009a090c (bool) : default=1 value=1
            readonly 0x009a090d (int) : min=0 max=2 step=1 value=1 flags=read-only"""
        cap=dict(controls=usb_controls(data))
        self.assertEqual(len(cap['controls']),3)
        self.assertEqual(validate_controls(cap,{'exposure_time_absolute':90},30)['auto_exposure'],1)
        for obj in ({'auto_exposure':2},{'auto_exposure':3,'exposure_time_absolute':40},
                    {'readonly':0},{'focus_auto':1.2},{'focus_auto':False},{'nonsense':1}):
            with self.assertRaises(ValueError):
                validate_controls(cap,obj,30)

    def test_windows_auto(self):
        cap=dict(controls=win_media.direct_controls('0 4 -12 -1 1 -6 3 1\n1 2 -128 127 1 4 2 2'))
        settings=validate_controls(cap,{'ds0_4':-7},30)
        with patch.object(win_media,'driver') as run:
            win_media.apply_controls('dshow:0:Camera',settings,cap)
            run.assert_called_once_with('dshow:0:Camera','0','4','-7','2')

    def test_exposure_limit_and_live(self):
        cap=dict(controls=[dict(key='ExposureTime',label='Pose',min=50,max=1000000,step=1,value=5000)])
        with self.assertRaises(ValueError):
            validate_controls(cap,dict(ExposureTime=33334),30)
        cam=SimpleNamespace(device='csi:0',settings={},pending_settings=dict(ExposureTime=10000),result='')
        with patch('pi_media.raw_frames',return_value=(x for x in [1,2])),patch('pi_media.configure_camera') as change:
            frames=camera_frames(cam)
            self.assertEqual(next(frames),1)
            change.assert_called_once_with(cam,dict(ExposureTime=10000))
            self.assertIsNone(cam.pending_settings)
            change.side_effect=ValueError('indisponible')
            cam.pending_settings=dict(ExposureTime=5000)
            self.assertEqual(next(frames),2)
            self.assertEqual(cam.settings,dict(ExposureTime=10000))
            self.assertIn('refusé',cam.result)
            frames.close()

    def test_usb_driver_does_not_hold_the_frame(self):
        import threading
        ready,release=threading.Event(),threading.Event()
        cam=SimpleNamespace(device='/dev/video0',settings={},pending_settings={'brightness':12},result='')
        def driver(cam,values):
            if values:
                ready.set()
                if not release.wait(2):
                    raise RuntimeError('blocking driver')
        with patch('pi_media.raw_frames',return_value=(x for x in [1,2])),patch('pi_media.configure_camera',driver):
            frames=camera_frames(cam)
            try:
                self.assertEqual(next(frames),1)
                self.assertTrue(ready.wait(1))
                self.assertEqual(next(frames),2)
                self.assertIsNotNone(cam.pending_settings)
            finally:
                release.set()
                frames.close()
            self.assertEqual(cam.settings,{'brightness':12})
