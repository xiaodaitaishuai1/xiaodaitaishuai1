import io
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from base64 import b64decode
from datetime import date, timedelta
from pathlib import Path

import profile_stats


class ProfileStatsTests(unittest.TestCase):
    def test_calendar_uses_tooltip_counts_and_keeps_empty_days(self):
        html = '''
            <td id="jan1" data-date="2026-01-01" class="ContributionCalendar-day"></td>
            <tool-tip for="jan1">No contributions on January 1st.</tool-tip>
            <td id="jan2" data-date="2026-01-02" class="ContributionCalendar-day"></td>
            <tool-tip for="jan2">1 contribution on January 2nd.</tool-tip>
            <td id="jan3" data-date="2026-01-03" class="ContributionCalendar-day"></td>
            <tool-tip for="jan3">1,234 contributions on January 3rd.</tool-tip>
        '''
        self.assertEqual(
            profile_stats.parse_calendar(html),
            {date(2026, 1, 1): 0, date(2026, 1, 2): 1, date(2026, 1, 3): 1234},
        )

    def test_current_streak_can_end_yesterday_but_a_gap_breaks_it(self):
        self.assertEqual(profile_stats.streaks([1, 2, 3, 0, 1, 1, 0]), (2, 3))
        self.assertEqual(profile_stats.streaks([1, 2, 3, 0, 0]), (0, 3))
        self.assertEqual(profile_stats.streaks([0, 0]), (0, 0))

    def test_activity_uses_one_point_per_day_including_zeroes(self):
        today = date(2026, 1, 20)
        html = profile_stats.render_activity(
            {today - timedelta(days=30): 3, today: 7}, today, profile_stats.THEMES['']
        )
        svg = ET.fromstring(html)
        points = svg.find('.//{*}polyline').get('points').split()
        self.assertEqual(len(points), 31)
        self.assertEqual(len({point.split(',')[1] for point in points}), 3)

    def test_profile_cards_have_consistent_dimensions(self):
        theme = profile_stats.THEMES['']
        today = date(2026, 1, 1)
        profile = dict(login='example', followers=0, following=0, public_repos=0)
        cards = [
            profile_stats.render_metrics(profile, today, 0, 0, 0, 0, 0, theme),
            profile_stats.render_streak(0, 0, theme),
            profile_stats.render_activity({}, today, theme),
        ]
        language_card = '''<svg xmlns="http://www.w3.org/2000/svg" width="620" height="165"
            viewBox="0 0 620 165"><rect data-testid="card-bg" height="99%"/>
            <g data-testid="card-title" transform="translate(25, 35)"/>
            <g data-testid="main-card-body" transform="translate(0, 55)"/></svg>'''
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'languages.svg'
            path.write_text(language_card, encoding='utf-8')
            profile_stats.resize_language_card(path)
            cards.append(path.read_text(encoding='utf-8'))

        for card in map(ET.fromstring, cards):
            self.assertEqual(card.get('width'), '620')
            self.assertEqual(card.get('height'), '228')

    def test_snake_background_keeps_snake_timing_independent(self):
        from PIL import Image
        from snake_background import decorate_snake

        frames = [Image.new('RGB', (16, 8), color) for color in ('red', 'blue')]
        source = io.BytesIO()
        frames[0].save(source, 'AVIF', save_all=True, append_images=frames[1:], duration=[50, 70], loop=0)
        svg = ET.fromstring('''<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -2 32 8" width="32" height="8">
            <style>:root{--ce:#eff2f5;--c0:#eff2f5}.c{animation:none 850ms linear infinite}</style>
            <rect class="c"/><rect class="u"/>
        </svg>''')

        decorate_snake(svg, source.getvalue())

        self.assertEqual(svg[0].tag, '{http://www.w3.org/2000/svg}svg')
        self.assertEqual(svg.get('viewBox'), '-2 -6 32 16')
        self.assertEqual(svg.get('height'), '16')
        self.assertEqual(svg[0].get('viewBox'), '0 0 16 8')
        poster, animation = svg[0].findall('{*}image')
        self.assertTrue(poster.get('href').startswith('data:image/jpeg;base64,'))
        mime, data = animation.get('href').split(',', 1)
        self.assertEqual(mime, 'data:image/avif;base64')
        self.assertEqual(b64decode(data), source.getvalue())
        self.assertIn('1000ms', svg.find('{*}style').text)
        self.assertIn('--ce:#eff2f566', svg.find('{*}style').text)
        self.assertEqual([rect.get('class') for rect in svg.findall('{*}rect')], ['c'])

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg is needed for the MP4 conversion test')
    def test_mp4_decodes_as_a_full_frame_animation(self):
        from PIL import Image
        from snake_background import decode_wallpaper

        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / 'source.mp4'
            wallpaper = Path(folder) / 'wallpaper.avif'
            frames = b''.join(Image.new('RGB', (32, 18), color).tobytes() for color in ('red', 'blue'))
            subprocess.run([
                'ffmpeg', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                '-s', '32x18', '-r', '2', '-i', 'pipe:0', '-pix_fmt', 'yuv420p', str(video),
            ], input=frames, check=True)

            decode_wallpaper(video, wallpaper)

            with Image.open(wallpaper) as animation:
                self.assertEqual(animation.format, 'AVIF')
                self.assertEqual(animation.size, (640, 360))
                self.assertGreater(animation.n_frames, 1)
                red = animation.convert('RGB').getpixel((0, 0))
                animation.seek(animation.n_frames - 1)
                blue = animation.convert('RGB').getpixel((0, 0))
                self.assertGreater(red[0], red[2])
                self.assertGreater(blue[2], blue[0])
