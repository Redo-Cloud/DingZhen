"""Windows 4K preview routing, simulated devices and errors. No GPU or clips required."""
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import main
import win_support


class DecoderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.temp = tmp.name
        self.meta = main.VideoMetadata(full_path='clip.MP4', width=3840, height=2160,
                                       duration=20, codec_name='hevc')
        self.meta.pix_fmt = 'yuv422p10le'
        self.probed = []
        self.attempts = []
        self.available = set()
        self.failed = set()
        binary = patch.object(main, 'get_binary_path', side_effect=lambda name: name)
        binary.start()
        self.addCleanup(binary.stop)
        self.gen = main.ThumbnailGenerator(self.temp, 'simple')
        self.gen._nvdec = False
        runner = patch.object(main, 'run_subprocess', self.run_command)
        runner.start()
        self.addCleanup(runner.stop)

    def run_command(self, args, timeout):
        backend = 'cpu'
        if '-init_hw_device' in args:
            device = args[args.index('-init_hw_device') + 1]
            backend = {'d3d11va=dz:,vendor_id=0x1002': 'amd',
                       'd3d11va=dz:,vendor_id=0x8086': 'intel'}[device]
            if 'lavfi' in args:
                self.probed.append(backend)
                return (0, '', '') if backend in self.available else (-1, '', 'Timeout')
            self.assertEqual(args[args.index('-hwaccel') + 1], 'd3d11va')
            self.assertEqual(args[args.index('-hwaccel_device') + 1], 'dz')
        elif '-hwaccel' in args:
            backend = args[args.index('-hwaccel') + 1]
        self.assertEqual(float(args[args.index('-ss')+1]), 10)
        self.attempts.append(backend)
        out = Path(args[-1])
        self.assertFalse(out.exists())
        if backend in self.failed:
            out.write_bytes(b'corrupt')
            return 0, '', 'decoder error'
        out.write_bytes(b'valid')
        return 0, '', ''

    def check_frame(self, order, suffix='mid'):
        self.attempts.clear()
        result = self.gen._thumb_at(self.meta, 10, suffix)
        self.assertEqual(Path(result).read_bytes(), b'valid')
        self.assertEqual(self.attempts, order)

    def test_intel(self):
        self.available.add('intel')
        self.meta.codec_name = 'h264'
        self.check_frame(['intel'])

    def test_amd(self):
        self.available.add('amd')
        self.check_frame(['amd'])

    def test_cuda_no_probes(self):
        self.gen._nvdec = True
        self.check_frame(['cuda'])
        self.assertEqual(self.probed, [])

    def test_hybrid(self):
        self.available.update(['amd', 'intel'])
        self.gen._nvdec = True
        self.failed.update(['cuda', 'amd'])
        self.check_frame(['cuda', 'amd', 'intel'])
        self.check_frame(['intel'], 'last')
        self.assertEqual(self.probed, ['amd', 'intel'])

    def test_failed_profiles(self):
        self.available.update(['amd', 'intel'])
        self.failed.update(self.available)
        self.check_frame(['amd', 'intel', 'cpu'])
        self.meta.full_path = 'another.mp4'
        self.check_frame(['cpu'])
        self.failed.clear()
        self.meta.pix_fmt = 'yuv420p'
        self.check_frame(['amd'], 'head')

    def test_probe_timeout(self):
        self.check_frame(['cpu'])
        self.check_frame(['cpu'], 'last')
        self.assertEqual(self.probed, ['amd', 'intel'])

    def test_excluded(self):
        self.meta.is_proxy = True
        self.assertFalse(self.gen.fast_decoder(self.meta))
        self.meta.is_proxy = False
        self.meta.full_path = 'clip.mts'
        self.assertFalse(self.gen.fast_decoder(self.meta))
        self.assertFalse(self.probed)


if __name__ == '__main__':
    unittest.main(verbosity=2)
