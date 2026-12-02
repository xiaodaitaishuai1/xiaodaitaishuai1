import re
import subprocess
import xml.etree.ElementTree as ET
from base64 import b64encode
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image


SVG = 'http://www.w3.org/2000/svg'
SNAKE_SPEED = 0.85


def decode_wallpaper(video, frames):
    subprocess.run([
        'ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin',
        '-i', str(video), '-map', '0:v:0', '-an',
        '-vf', 'fps=12,scale=640:-2:flags=lanczos',
        '-c:v', 'libaom-av1', '-pix_fmt', 'yuv420p', '-crf', '24', '-b:v', '0',
        '-cpu-used', '5', '-threads', '4', '-row-mt', '1', '-still-picture', '0',
        '-loop', '0', str(frames),
    ], check=True)


def decorate_snake(root, wallpaper):
    style = root.find(f'{{{SVG}}}style')
    if style is None or not style.text:
        raise ValueError('Missing snake stylesheet')
    stylesheet, durations = re.subn(
        r'\b(\d+)ms\b', lambda match: f'{round(int(match[1]) / SNAKE_SPEED)}ms', style.text
    )
    if not durations:
        raise ValueError('Missing snake animation duration')

    # Empty cells use these two CSS variables, including when the snake eats a contribution.
    style.text, colors = re.subn(r'(--(?:ce|c0):#[0-9a-fA-F]{6})(?=[;}])', r'\g<1>66', stylesheet)
    if colors != 2:
        raise ValueError('Missing snake empty-cell colors')
    for rect in root.findall(f'{{{SVG}}}rect'):
        if 'u' in rect.get('class', '').split():
            root.remove(rect)

    x, y, width, height = map(float, root.attrib['viewBox'].split())
    poster = BytesIO()
    with Image.open(BytesIO(wallpaper)) as image:
        pixel_width, pixel_height = image.size
        image.convert('RGB').save(poster, 'JPEG', quality=85, optimize=True)

    wallpaper_height = width * pixel_height / pixel_width
    canvas_height = max(height, wallpaper_height)
    center_y = y + height / 2
    root.set('viewBox', f'{x:g} {center_y - canvas_height / 2:g} {width:g} {canvas_height:g}')
    root.set('height', f'{canvas_height:g}')
    layer = ET.Element(f'{{{SVG}}}svg', {
        'x': f'{x:g}', 'y': f'{center_y - wallpaper_height / 2:g}',
        'width': f'{width:g}', 'height': f'{wallpaper_height:g}',
        'viewBox': f'0 0 {pixel_width} {pixel_height}',
    })
    # Keep a JPEG first frame visible in browsers without AVIF decoding.
    size = {'width': str(pixel_width), 'height': str(pixel_height)}
    for mime, payload in (('jpeg', poster.getvalue()), ('avif', wallpaper)):
        href = f'data:image/{mime};base64,' + b64encode(payload).decode('ascii')
        ET.SubElement(layer, f'{{{SVG}}}image', size, href=href)
    ET.SubElement(layer, f'{{{SVG}}}rect', size, fill='#000', opacity='0.25')
    root.insert(0, layer)


if __name__ == '__main__':
    ET.register_namespace('', SVG)
    with TemporaryDirectory() as work_dir:
        frames = Path(work_dir) / 'wallpaper.avif'
        decode_wallpaper(Path('assets/snake-wallpaper.mp4'), frames)
        wallpaper = frames.read_bytes()
        for path in (Path('dist/snake.svg'), Path('dist/snake-dark.svg')):
            tree = ET.parse(path)
            decorate_snake(tree.getroot(), wallpaper)
            tree.write(path, encoding='utf-8')
