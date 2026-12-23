"""PDF 卡片回归。只使用本地模拟数据，测试不需要 FFmpeg 或联网。"""
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from reportlab.lib.units import cm

from main import PDFReportBuilder, VideoMetadata


class ObservedBuilder(PDFReportBuilder):
    def _video_card(self, meta, avail_w, images, params):
        block = super()._video_card(meta, avail_w, images, params)
        card = block._content[0]
        self.sizes.append(card.wrap(avail_w, 1000))
        return block


class CardLayoutTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / 'still.jpg'
        Image.new('RGB', (320, 180), '#267095').save(self.source)

    def clip(self, i, **updates):
        name = f'A001_C{i:03d}.mov'
        props = dict(filename=name, root_folder=str(self.root), rel_path=name,
                     full_path=str(self.root / name), created_time=1797800000,
                     width=3840, height=2160, duration=62, file_size=1250000000,
                     resolution='3840x2160', container='MOV', frame_rate_val=24,
                     frame_rate_str='24 fps', codec_display='Apple ProRes 422 HQ',
                     chroma_subsampling='4:2:2', audio_tracks=2, channel_config='2×单声道',
                     thumbnail_path=str(self.source), multi_thumbs=[str(self.source)]*3,
                     thumb_width=320, thumb_height=180)
        props.update(updates)
        return VideoMetadata(**props)

    def render(self, clips, mode):
        doc = ObservedBuilder('卡片回归', [str(self.root)], mode)
        doc.sizes = []
        doc.build(clips, [], str(self.root / (mode + '.pdf')), False)
        return doc.sizes, dict(next(iter(doc._card_pages.values()))), doc._page_count

    def test_eight_per_page(self):
        clips = [self.clip(i) for i in range(24)]
        for i,m in enumerate(clips[::2]):
            m.has_proxy = True
            m.proxy_meta = self.clip(100+i, resolution='1920x1080', file_size=30000000)
        for mode in ('simple', 'detailed'):
            sizes, counts, pages = self.render(clips, mode)
            self.assertEqual(counts, {3:8,4:8,5:8})
            self.assertEqual(pages, 5)
            self.assertEqual(len(sizes), 24)
            for width, height in sizes:
                self.assertAlmostEqual(width, 18*cm)
                self.assertAlmostEqual(height, 89.92024, places=4)

    def test_aspect_ratios_and_missing_frame(self):
        clips = [self.clip(1,thumb_height=130), self.clip(2,thumb_width=180,thumb_height=320,is_portrait=True),
                 self.clip(3,thumbnail_path='',multi_thumbs=[])]
        a, b = [self.render(clips, mode)[0] for mode in ('simple','detailed')]
        for (w,h),(w2,h2) in zip(a,b):
            self.assertAlmostEqual(w,w2)
            self.assertAlmostEqual(h,h2)
            self.assertGreaterEqual(h,89.92)

    def test_nested_folder_boundaries(self):
        for n in (1, 7, 8, 9, 16, 17, 24, 25):
            clips = [self.clip(i, rel_path=f'摄影机 A/第 3 天/A{i:04d}.mov') for i in range(n)]
            expected = {3+i//8:min(8,n-i) for i in range(0,n,8)}
            for mode in ('simple','detailed'):
                with self.subTest(n=n,mode=mode):
                    sizes, counts, pages = self.render(clips,mode)
                    self.assertEqual(counts,expected)
                    self.assertEqual(pages,2+len(expected))

    def test_wrapped_fields(self):
        long_title = 'A&B_' + '海岸线拍摄素材_'*10 + 'END.mov'
        marked = self.clip(1,filename=long_title,is_anomaly=True,need_verify=True,
                           has_proxy=True,proxy_meta=self.clip(20),proxy_param_mismatch=True,
                           proxy_mismatch_detail='帧率50→25、声道1→2')
        long_codec = self.clip(2,codec_display='Apple ProRes 4444 XQ '*4,
                               is_anomaly=True,anomaly_fields={'codec'})
        for mode in ('simple','detailed'):
            sizes, counts, _ = self.render([marked,long_codec],mode)
            self.assertEqual(sum(counts.values()),2)
            for w,h in sizes:
                self.assertAlmostEqual(w,18*cm)
                self.assertGreater(h,94)


if __name__ == '__main__':
    unittest.main()
