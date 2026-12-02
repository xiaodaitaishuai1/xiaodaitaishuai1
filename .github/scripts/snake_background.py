import re
import subprocess
import xml.etree.ElementTree as ET
from base64 import b64encode
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageSequence


SVG = 'http://www.w3.org/2000/svg'
SNAKE_SPEED = 0.85


def decode_wallpaper(video, frames):
    subprocess.run([
        'ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin',
        '-i', str(video), '-map', '0:v:0', '-an',
        '-vf', 'fps=12,scale=640:-2:flags=lanczos',
        '-c:v', 'libwebp_anim', '-lossless', '1', '-compression_level', '2',
        '-loop', '0', str(frames),
    ], check=True)


def wallpaper_layer(x, y, width, height, wallpaper):
    tile_width, tile_height = wallpaper.size
    columns = min(wallpaper.n_frames, 10)
    rows = (wallpaper.n_frames + columns - 1) // columns
    atlas = Image.new('RGB', (tile_width * columns, tile_height * rows))
    offsets, starts = [], []
    duration = 0
    for index, frame in enumerate(ImageSequence.Iterator(wallpaper)):
        left = index % columns * tile_width
        top = index // columns * tile_height
        atlas.paste(frame.convert('RGB'), (left, top))
        offsets.append(f'{-left} {-top}')
        starts.append(duration)
        duration += max(10, frame.info.get('duration', 0))

    encoded = BytesIO()
    atlas.save(encoded, 'WEBP', quality=76)
    layer = ET.Element(f'{{{SVG}}}svg', {
        'x': f'{x:g}', 'y': f'{y:g}', 'width': f'{width:g}', 'height': f'{height:g}',
        'viewBox': f'0 0 {tile_width} {tile_height}', 'overflow': 'hidden',
    })
    image = ET.SubElement(layer, f'{{{SVG}}}image', {
        'width': str(atlas.width), 'height': str(atlas.height),
        'href': 'data:image/webp;base64,' + b64encode(encoded.getvalue()).decode('ascii'),
    })
    # Animate the atlas within the SVG so it plays when GitHub loads it as an image.
    ET.SubElement(image, f'{{{SVG}}}animateTransform', {
        'attributeName': 'transform', 'type': 'translate', 'calcMode': 'discrete',
        'values': ';'.join(offsets), 'keyTimes': ';'.join(f'{start / duration:.12g}' for start in starts),
        'dur': f'{duration}ms', 'repeatCount': 'indefinite',
    })
    ET.SubElement(layer, f'{{{SVG}}}rect', {
        'width': str(tile_width), 'height': str(tile_height), 'fill': '#000', 'opacity': '0.25',
    })
    return layer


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
    wallpaper_height = width * wallpaper.height / wallpaper.width
    canvas_height = max(height, wallpaper_height)
    center_y = y + height / 2
    root.set('viewBox', f'{x:g} {center_y - canvas_height / 2:g} {width:g} {canvas_height:g}')
    root.set('height', f'{canvas_height:g}')
    root.insert(0, wallpaper_layer(x, center_y - wallpaper_height / 2, width, wallpaper_height, wallpaper))


if __name__ == '__main__':
    ET.register_namespace('', SVG)
    with TemporaryDirectory() as work_dir:
        frames = Path(work_dir) / 'wallpaper.webp'
        decode_wallpaper(Path('assets/snake-wallpaper.mp4'), frames)
        with Image.open(frames) as wallpaper:
            for path in (Path('dist/snake.svg'), Path('dist/snake-dark.svg')):
                tree = ET.parse(path)
                decorate_snake(tree.getroot(), wallpaper)
                tree.write(path, encoding='utf-8')
