import io
import unittest
import xml.etree.ElementTree as ET
from datetime import date, timedelta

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

    def test_snake_background_keeps_snake_timing_independent(self):
        from PIL import Image
        from snake_background import decorate_snake

        frames = [Image.new('RGB', (16, 8), color) for color in ('red', 'blue')]
        source = io.BytesIO()
        frames[0].save(source, 'GIF', save_all=True, append_images=frames[1:], duration=[50, 70])
        source.seek(0)
        svg = ET.fromstring('''<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -2 32 8" width="32" height="8">
            <style>:root{--ce:#eff2f5;--c0:#eff2f5}.c{animation:none 850ms linear infinite}</style>
            <rect class="c"/><rect class="u"/>
        </svg>''')

        with Image.open(source) as gif:
            decorate_snake(svg, gif)

        self.assertEqual(svg[0].tag, '{http://www.w3.org/2000/svg}svg')
        self.assertEqual(svg.get('viewBox'), '-2 -6 32 16')
        self.assertEqual(svg.get('height'), '16')
        self.assertEqual(svg[0].get('viewBox'), '0 0 16 8')
        animation = svg.find('.//{*}animateTransform')
        self.assertEqual(animation.get('dur'), '120ms')
        self.assertEqual(animation.get('keyTimes'), '0;0.416666666667')
        self.assertIn('1000ms', svg.find('{*}style').text)
        self.assertIn('--ce:#eff2f566', svg.find('{*}style').text)
        self.assertEqual([rect.get('class') for rect in svg.findall('{*}rect')], ['c'])
