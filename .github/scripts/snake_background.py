import re
import xml.etree.ElementTree as ET
from base64 import b64encode
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageSequence


SVG = 'http://www.w3.org/2000/svg'
SNAKE_SPEED = 0.85


def wallpaper_layer(x, y, width, height, gif):
    tile_width, tile_height = gif.size
    columns = min(gif.n_frames, 10)
    rows = (gif.n_frames + columns - 1) // columns
    atlas = Image.new('RGB', (tile_width * columns, tile_height * rows))
    offsets, starts = [], []
    duration = 0
    for index, frame in enumerate(ImageSequence.Iterator(gif)):
        left = index % columns * tile_width
        top = index // columns * tile_height
        atlas.paste(frame.convert('RGB'), (left, top))
        offsets.append(f'{-left} {-top}')
        starts.append(duration)
        duration += max(10, frame.info.get('duration', 0))

    encoded = BytesIO()
    atlas.save(encoded, 'JPEG', quality=82, optimize=True)
    layer = ET.Element(f'{{{SVG}}}svg', {
        'x': f'{x:g}', 'y': f'{y:g}', 'width': f'{width:g}', 'height': f'{height:g}',
        'viewBox': f'0 0 {tile_width} {tile_height}', 'overflow': 'hidden',
    })
    image = ET.SubElement(layer, f'{{{SVG}}}image', {
        'width': str(atlas.width), 'height': str(atlas.height),
        'href': 'data:image/jpeg;base64,' + b64encode(encoded.getvalue()).decode('ascii'),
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


def decorate_snake(root, gif):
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
    wallpaper_height = width * gif.height / gif.width
    canvas_height = max(height, wallpaper_height)
    center_y = y + height / 2
    root.set('viewBox', f'{x:g} {center_y - canvas_height / 2:g} {width:g} {canvas_height:g}')
    root.set('height', f'{canvas_height:g}')
    root.insert(0, wallpaper_layer(x, center_y - wallpaper_height / 2, width, wallpaper_height, gif))


if __name__ == '__main__':
    ET.register_namespace('', SVG)
    for path in (Path('dist/snake.svg'), Path('dist/snake-dark.svg')):
        tree = ET.parse(path)
        with Image.open('assets/snake-wallpaper.gif') as gif:
            decorate_snake(tree.getroot(), gif)
        tree.write(path, encoding='utf-8')
