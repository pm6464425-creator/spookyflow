import json, re, unicodedata, urllib.request, urllib.parse, io, hashlib, time, concurrent.futures
from pathlib import Path
from PIL import Image, ImageOps, ImageFilter
Image.MAX_IMAGE_PIXELS=30000000
ROOT=Path('snes-v5-output'); ROOT.mkdir(exist_ok=True)
COV=ROOT/'COVERS'; COV.mkdir(exist_ok=True)
REPOS=['Nintendo_-_Super_Nintendo_Entertainment_System','Nintendo_-_Satellaview']
def req(url, cap=20*1024*1024, attempts=2):
    for i in range(attempts):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'SpookyFlow-SNES-cover-tool/5.0','Accept':'*/*'}),timeout=15) as r:
                b=r.read(cap+1)
                if len(b)>cap:raise ValueError('oversized')
                return b
        except Exception as e:
            if getattr(e,'code',None) in (404,410) or i+1==attempts:raise
            time.sleep(0.5)
def norm(x):
    x=unicodedata.normalize('NFKD',x).casefold().replace('½','1-2')
    x=''.join(c for c in x if not unicodedata.combining(c))
    x=re.split(r'\(',x,1)[0].strip()
    x=re.sub(r'\s*,\s*(the|a|an)(?=\s*-|$)',r'',x)
    x=re.sub(r'^(the|a|an)\s+','',x)
    return ''.join(c for c in x if c.isalnum())
def rank(name):
    low=name.lower()
    if any(t in low for t in ('(beta','(proto','(sample','taikenban','(demo','(pirate','(arcade','(unl','(caravan event','(virtual console','(seiken densetsu collection')):return 100
    return 0 if '(spain)' in low else 1 if '(europe' in low else 2 if '(usa' in low else 3 if '(japan' in low else 4
index={}
catalog=[]
for repo in REPOS:
    api='https://api.github.com/repos/libretro-thumbnails/'+repo+'/git/trees/master?recursive=1'
    data=json.loads(Path('snes-v5-source-index.json').read_text(encoding='utf8'))[REPOS.index(repo)]
    assert not data.get('truncated')
    for x in data['tree']:
        p=x['path']
        if p.startswith('Named_Boxarts/') and p.lower().endswith('.png') and x.get('size',0)>1500:
            title=p.split('/',1)[1][:-4]
            url='https://raw.githubusercontent.com/libretro-thumbnails/'+repo+'/master/'+urllib.parse.quote(p,safe='/')
            row={'title':title,'url':url,'size':x['size'],'rank':rank(title)}
            catalog.append(row)
            index.setdefault(norm(title),[]).append(row)
(ROOT/'CATALOGO_PORTADAS.json').write_text(json.dumps(catalog,ensure_ascii=False),encoding='utf8')
# Include the No-Intro DAT to support actual ROM identification on Windows.
for name in ['Nintendo - Super Nintendo Entertainment System','Nintendo - Satellaview']:
    try:
        path='metadat/no-intro/'+name+'.dat'
        b=req('https://raw.githubusercontent.com/libretro/libretro-database/master/'+urllib.parse.quote(path,safe='/'))
        (ROOT/(name+'.dat')).write_bytes(b)
        print('DAT',name,len(b),flush=True)
    except Exception as e:print('DAT unavailable',name,repr(e),flush=True)
def render(im):
    im=ImageOps.exif_transpose(im).convert('RGB')
    # Entire authentic cover retained, centred over a dark blurred extension.
    bg=ImageOps.fit(im,(384,268),method=Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(16))
    bg=Image.blend(bg,Image.new('RGB',(384,268),(13,17,26)),0.65)
    fg=ImageOps.contain(im,(384,268),method=Image.Resampling.LANCZOS)
    bg.paste(fg,((384-fg.width)//2,(268-fg.height)//2))
    return bg
def work(line):
    fields=line.split('|');name=fields[0]+'.png';keys={norm(x) for x in fields if x!='!custom'}
    record={'name':name,'status':'PENDING','attempts':[]}
    if '!custom' in fields:
        record['reason']='Special variant, exact identity or artwork not verified';return record
    options=sorted({r['url']:r for k in keys for r in index.get(k,[]) if r['rank']<100}.values(),key=lambda r:(r['rank'],-r['size'],r['title']))
    best=None
    for row in options[:5]:
        try:
            raw=req(row['url'],12*1024*1024)
            im=Image.open(io.BytesIO(raw));im.load();w,h=im.size
            if min(w,h)<100 or not 0.25<=w/h<=3.0:raise ValueError('invalid dimensions')
            # Prefer region first, native effective resolution next. Never accept a prototype.
            score=(-row['rank'],min(w/384,h/268),w*h)
            if best is None or score>best[0]:best=(score,im.copy(),row,w,h,hashlib.sha256(raw).hexdigest())
            record['attempts'].append({'url':row['url'],'result':'OK','width':w,'height':h})
        except Exception as e:record['attempts'].append({'url':row['url'],'result':str(e)})
    if best:
        _,im,row,w,h,digest=best
        render(im).save(COV/name,format='PNG',optimize=True)
        record.update(status='ORIGINAL_ADAPTADA',title=row['title'],url=row['url'],width=w,height=h,source_sha256=digest)
    else:record['reason']='No verified exact front available from catalog'
    print(record['status'],name,record.get('title',''),flush=True)
    return record
lines=list(dict.fromkeys(x.strip('\r') for x in Path('snes-v5-pending.txt').read_text(encoding='utf8').splitlines() if x.strip()))
assert len(lines)>=100,len(lines)
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool: results=list(pool.map(work,lines))
(ROOT/'FUENTES_COMPLEMENTO.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
print('VERIFIED NEW',len(list(COV.glob('*.png'))),'of',len(lines),flush=True)
for p in COV.glob('*.png'):
    with Image.open(p) as im:
        assert im.size==(384,268) and im.format=='PNG';im.load()
