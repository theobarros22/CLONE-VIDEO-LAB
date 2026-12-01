from pathlib import Path
from PIL import Image, ImageDraw

p = Path('.tools/enhypen-test')
files = sorted(p.glob('mao-??_?.png'))
out = Image.new('RGB', (600, 720), (210,210,210))
draw = ImageDraw.Draw(out)
for i, file in enumerate(files):
    image = Image.open(file).convert('RGBA')
    image.thumbnail((180,160))
    x, y = i % 3 * 200, i // 3 * 180
    out.paste(image, (x + (200-image.width)//2, y+15), image)
    draw.text((x+5,y+2), file.stem, fill=(0,0,0))
out.save(p / 'contato-maos.png')
