import re
import xml.etree.ElementTree as ET
from base64 import b64encode
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageSequence


SVG = 'http://www.w3.org/2000/svg'
SNAKE_SPEED = 0.85
GRID_SCALE = 13 / 16
BOTTOM_MARGIN = 10


def encode_wallpaper(path):
    output = BytesIO()
    with Image.open(path) as gif:
        durations = [frame.info['duration'] for frame in ImageSequence.Iterator(gif)]
        gif.seek(0)
        gif.save(output, 'AVIF', save_all=True, duration=durations, quality=80)
    return output.getvalue()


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

    x, _, width, height = map(float, root.attrib['viewBox'].split())
    poster = BytesIO()
    with Image.open(BytesIO(wallpaper)) as image:
        pixel_width, pixel_height = image.size
        image.convert('RGB').save(poster, 'JPEG', quality=85, optimize=True)

    wallpaper_height = width * pixel_height / pixel_width
    canvas_height = max(height, wallpaper_height)
    root.set('viewBox', f'0 0 {width:g} {canvas_height:g}')
    root.set('height', f'{canvas_height:g}')
    layer = ET.Element(f'{{{SVG}}}svg', {
        'y': f'{(canvas_height - wallpaper_height) / 2:g}',
        'width': f'{width:g}', 'height': f'{wallpaper_height:g}',
        'viewBox': f'0 0 {pixel_width} {pixel_height}',
    })
    # Keep a JPEG first frame visible in browsers without AVIF decoding.
    size = {'width': str(pixel_width), 'height': str(pixel_height)}
    for mime, payload in (('jpeg', poster.getvalue()), ('avif', wallpaper)):
        href = f'data:image/{mime};base64,' + b64encode(payload).decode('ascii')
        ET.SubElement(layer, f'{{{SVG}}}image', size, href=href)
    gradient = ET.SubElement(layer, f'{{{SVG}}}linearGradient', {
        'id': 'grid-shade', 'x2': '0%', 'y2': '100%',
    })
    for offset, opacity in [('65%', '0'), ('75%', '0.32'), ('82%', '0.78'), ('100%', '0.94')]:
        ET.SubElement(gradient, f'{{{SVG}}}stop', {
            'offset': offset, 'stop-color': '#414155', 'stop-opacity': opacity,
        })
    ET.SubElement(layer, f'{{{SVG}}}rect', size, fill='url(#grid-shade)')
    root.insert(0, layer)

    # Platane/snk uses seven 16px rows and the snake can travel one row below them.
    left = width / 2 - (x + width / 2) * GRID_SCALE
    top = canvas_height - BOTTOM_MARGIN - 8 * 16 * GRID_SCALE
    grid = ET.SubElement(root, f'{{{SVG}}}g', {
        'transform': f'translate({left:g} {top:g}) scale({GRID_SCALE:g})',
    })
    for rect in root.findall(f'{{{SVG}}}rect'):
        root.remove(rect)
        if 'u' not in rect.get('class', '').split():
            grid.append(rect)


if __name__ == '__main__':
    ET.register_namespace('', SVG)
    wallpaper = encode_wallpaper(Path('assets/snake-wallpaper-blink.gif'))
    for path in (Path('dist/snake.svg'), Path('dist/snake-dark.svg')):
        tree = ET.parse(path)
        decorate_snake(tree.getroot(), wallpaper)
        tree.write(path, encoding='utf-8')
