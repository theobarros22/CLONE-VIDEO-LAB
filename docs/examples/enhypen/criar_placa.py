from pathlib import Path
import os
from PIL import Image, ImageDraw, ImageFont, ImageOps

p = Path('.tools/enhypen-test')
im = Image.new('RGBA', (1080, 260), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.line([(247, 0), (247, 75)], fill=(86, 64, 49, 255), width=3)
d.line([(833, 0), (833, 75)], fill=(86, 64, 49, 255), width=3)
d.rounded_rectangle((188, 65, 896, 204), radius=3, fill=(41, 30, 29, 80))
d.rectangle((183, 59, 891, 197), fill=(225, 219, 204, 255), outline=(52, 45, 40, 255), width=4)
d.rectangle((183, 59, 891, 67), fill=(162, 86, 53, 255))
for x in (247, 833):
    d.ellipse((x-6, 54, x+6, 66), fill=(150, 110, 46, 255), outline=(90, 65, 32, 255), width=2)
thumb = Image.open(p / 'master-aprovado.png').convert('RGB')
thumb = ImageOps.fit(thumb, (105, 110), method=Image.Resampling.LANCZOS, centering=(.5, .58))
im.paste(thumb, (199, 75))
d.rectangle((198, 74, 305, 185), outline=(80, 67, 55, 255), width=2)
fonts = Path(os.environ['WINDIR']) / 'Fonts'
font1 = ImageFont.truetype(str(fonts / 'arialbd.ttf'), 45)
font2 = ImageFont.truetype(str(fonts / 'arial.ttf'), 29)
d.text((327, 79), 'I Want You', font=font1, fill=(39, 35, 32, 255))
d.text((329, 137), 'ENHYPEN', font=font2, fill=(138, 65, 43, 255))
im.save(p / 'placa-titulo.png')
