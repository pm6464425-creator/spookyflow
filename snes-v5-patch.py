from pathlib import Path
import urllib.request, urllib.parse, io, json, hashlib
from PIL import Image,ImageOps,ImageFilter
items=[
("James Pond 3 - Operation Starfish (ESP).png","Operation Starfi5h (Europe).png"),
("Prince of Persia 2 - The Shadow & The Flame.png","Prince of Persia 2 (Europe).png"),
("Tom & Jerry (ESP).png","Tom and Jerry (Europe).png"),
("Super Bomberman 4 (Japan) (T-En by Svambo v1.0).png","Super Bomberman 4 (Japan).png"),
("Super Bomberman 5 (Japan) (T-En by Psyklax Beta) (Add by Svambo v1.0) (i).png","Super Bomberman 5 (Japan).png")]
out=Path('snes-v5-patch');out.mkdir(exist_ok=True);cov=out/'COVERS';cov.mkdir(exist_ok=True)
rows=[]
for name,source in items:
    url='https://raw.githubusercontent.com/libretro-thumbnails/Nintendo_-_Super_Nintendo_Entertainment_System/master/Named_Boxarts/'+urllib.parse.quote(source)
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'SNES-V5'}),timeout=25) as r:raw=r.read(12*1024*1024)
    with Image.open(io.BytesIO(raw)) as im:
        im.load();w,h=im.size;assert min(w,h)>=100
        im=im.convert('RGB')
        bg=ImageOps.fit(im,(384,268),Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(16))
        bg=Image.blend(bg,Image.new('RGB',(384,268),(13,17,26)),.65)
        fg=ImageOps.contain(im,(384,268),Image.Resampling.LANCZOS)
        bg.paste(fg,((384-fg.width)//2,(268-fg.height)//2))
        bg.save(cov/name,'PNG',optimize=True)
    rows.append(dict(name=name,status='ORIGINAL_ADAPTADA',title=source[:-4],url=url,width=w,height=h,source_sha256=hashlib.sha256(raw).hexdigest()))
    print(name,source,w,h,flush=True)
(out/'FUENTES_PATCH.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
