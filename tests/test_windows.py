import unittest
from unittest.mock import patch
from windows import win_media

class Windows(unittest.TestCase):
    def test_video_only_duplicate_and_spaces(self):
        data='''[dshow @ a] "Caméra USB" (video)
[dshow @ a]   Alternative name "@device_pnp_abcd"
[dshow @ a] "Caméra USB" (video)
[dshow @ a] "Caméra USB" (audio)'''
        result=win_media.parse_devices(data)
        self.assertEqual(list(result),['dshow:0:Caméra USB','dshow:1:Caméra USB'])
        self.assertEqual(result['dshow:1:Caméra USB'],'Caméra USB · 2')

    @patch.object(win_media,'ffmpeg',return_value='C:/Program Files/ffmpeg.exe')
    def test_capture(self,_):
        cmd=win_media.capture_command('dshow:1:HD Cam & USB',1920,1080,30)
        self.assertEqual(cmd[cmd.index('-i')+1],'video=HD Cam & USB')
        self.assertEqual(cmd[cmd.index('-video_device_number')+1],'1')
        self.assertIn('1920x1080',cmd)
        self.assertIn('yuv420p',cmd)
        self.assertIn('-an',cmd)
        self.assertEqual(cmd[-1],'pipe:1')
        with self.assertRaises(ValueError):
            win_media.capture_command('/dev/video0',640,480,30)
