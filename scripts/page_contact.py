import sys, os
from PIL import Image
# usage: page_contact.py pages_dir out.png [width_per_page=600]
src, out = sys.argv[1], sys.argv[2]; w = int(sys.argv[3]) if len(sys.argv) > 3 else 600
fs = sorted((f for f in os.listdir(src) if f.startswith('page_') and f.endswith('.png')), key=lambda f: (len(f), f))
ims = [Image.open(os.path.join(src, f)).convert('RGB') for f in fs]
h = int(ims[0].height * w / ims[0].width)
sheet = Image.new('RGB', (len(ims) * (w + 10) + 10, h + 20), 'black')
for k, im in enumerate(ims): sheet.paste(im.resize((w, h), Image.LANCZOS), (10 + k * (w + 10), 10))
sheet.save(out); print(len(ims), 'pages ->', out)
