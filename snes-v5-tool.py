#!/usr/bin/env python3
"""SpookyFlow SNES standalone cover manager. Never modifies ROMs or PS3."""
import argparse, csv, hashlib, io, json, os, re, sys, tempfile, time, unicodedata, urllib.parse, urllib.request, zipfile, zlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageOps, ImageDraw, ImageFont, ImageFilter
Image.MAX_IMAGE_PIXELS=30000000
SIZE=(384,268)
ROM_EXT={'.sfc','.smc','.fig','.zip','.bin'}
MAX_ROM=64*1024*1024
def load(p, default=None):
    try:return json.loads(p.read_text(encoding='utf-8-sig'))
    except FileNotFoundError:
        if default is not None:return default
        raise
def atomic(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent,prefix='.sf-',delete=False) as f:
        q=Path(f.name);f.write(b)
    try:os.replace(q,p)
    finally:
        if q.exists():q.unlink()
def save_json(p,o):atomic(p,json.dumps(o,ensure_ascii=False,indent=2).encode('utf8'))
def sha(b):return hashlib.sha256(b).hexdigest()
def manifest(root):
    m=load(root/'MANIFIESTO_477.json');items=m['juegos'];names=set();roms=set()
    for item in items:
        n=item['salida']
        if Path(n).name!=n or not n.lower().endswith('.png') or n.casefold() in names:raise ValueError('Nombre PNG invalido o duplicado: '+n)
        names.add(n.casefold())
        for rom in item['roms']:
            if Path(rom).name!=rom or Path(rom).stem+'.png'!=n or rom.casefold() in roms:raise ValueError('Inventario ROM incompatible: '+rom)
            roms.add(rom.casefold())
    if len(items)!=477 or len(roms)!=479:raise ValueError('Inventario debe ser 479 ROM / 477 PNG')
    return items
def valid(b):
    try:
        if not b.startswith(b'\x89PNG\r\n\x1a\n'):return False
        with Image.open(io.BytesIO(b)) as im:
            if im.size!=SIZE or im.format!='PNG':return False
            im.load()
        return True
    except Exception:return False
def read_valid(p):
    try:
        b=p.read_bytes();return b if valid(b) else None
    except OSError:return None
def png(im):
    b=io.BytesIO();im.save(b,format='PNG',optimize=True)
    data=b.getvalue()
    if not valid(data):raise ValueError('PNG de salida invalido')
    return data
def render(im):
    im=ImageOps.exif_transpose(im).convert('RGB')
    bg=ImageOps.fit(im,SIZE,Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(16))
    bg=Image.blend(bg,Image.new('RGB',SIZE,(13,17,26)),0.65)
    fg=ImageOps.contain(im,SIZE,Image.Resampling.LANCZOS)
    bg.paste(fg,((384-fg.width)//2,(268-fg.height)//2))
    return png(bg)
def font(size):
    for f in [Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/'arialbd.ttf',Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')]:
        try:return ImageFont.truetype(str(f),size)
        except OSError:pass
    return ImageFont.load_default(size=size)
def custom(name):
    seed=hashlib.sha256(name.encode('utf8')).digest()
    bg=(25+seed[0]//7,25+seed[1]//7,38+seed[2]//7)
    accent=(110+seed[3]//3,110+seed[4]//3,110+seed[5]//3)
    im=Image.new('RGB',SIZE,bg);d=ImageDraw.Draw(im)
    for i in range(-268,384,36):d.line((i,0,i+268,268),fill=tuple(min(255,x+12) for x in bg),width=8)
    d.rectangle((0,0,383,39),fill=(18,20,28));d.rectangle((0,40,383,43),fill=accent)
    d.text((18,11),'SUPER NINTENDO  /  SNES',font=font(16),fill='white')
    d.rounded_rectangle((15,58,369,217),radius=12,fill=(20,24,35),outline=accent,width=2)
    title=Path(name).stem
    for size in range(25,10,-1):
        f=font(size);lines=[];line=''
        for word in title.split():
            candidate=(line+' '+word).strip()
            if line and d.textlength(candidate,font=f)>326:lines.append(line);line=word
            else:line=candidate
        if line:lines.append(line)
        if len(lines)*(size+5)<=142 and all(d.textlength(t,font=f)<=326 for t in lines):break
    y=137-len(lines)*(size+5)//2
    for t in lines:
        d.text((192,y),t,font=f,fill='white',anchor='mt');y+=size+5
    d.text((192,240),'PORTADA PERSONALIZADA',font=font(14),fill=accent,anchor='mt')
    return png(im)
def key(t):
    t=unicodedata.normalize('NFKD',t).casefold()
    t=''.join(c for c in t if not unicodedata.combining(c))
    t=t.split('(',1)[0].strip()
    t=re.sub(r'\s*,\s*(the|a|an)(?=\s*-|$)','',t)
    t=re.sub(r'^(the|a|an)\s+','',t)
    return ''.join(c for c in t if c.isalnum())
def urls(item,cat):
    out={}
    keys={key(item['nombre'])}
    for src in item.get('fuentes',[]):
        title=src.get('titulo','').removesuffix('.png')
        # Source labels are prior V4 evidence, not fuzzy name guesses.
        if title and title!='Portada frontal identificada':keys.add(key(title))
        url=src.get('url','')
        if url.startswith('https://thumbnails.libretro.com/Nintendo%20-%20Super%20Nintendo%20Entertainment%20System/Named_Boxarts/'):
            url='https://raw.githubusercontent.com/libretro-thumbnails/Nintendo_-_Super_Nintendo_Entertainment_System/master/Named_Boxarts/'+url.split('/Named_Boxarts/',1)[1]
        if urllib.parse.urlparse(url).hostname in {'raw.githubusercontent.com','images.launchbox-app.com','gamesdb-images.launchbox.gg'}:
            if not any(x in title.lower() for x in ('(beta','(proto','(sample','(demo','(arcade','(caravan event')):out[url]={'url':url,'title':title,'rank':5,'size':0}
    for row in cat:
        if key(row['title']) in keys and row.get('rank',100)<100:
            out[row['url']]=row
    return sorted(out.values(),key=lambda r:(r.get('rank',9),-r.get('size',0),r['title']))[:8]
def fetch(url):
    if urllib.parse.urlparse(url).scheme!='https':raise ValueError('solo HTTPS')
    for i in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'SpookyFlowSNES/5.0'}),timeout=12) as r:
                data=r.read(12*1024*1024+1)
                if len(data)>12*1024*1024:raise ValueError('limite de descarga')
                return data
        except Exception as e:
            if getattr(e,'code',None) in (403,404,410) or i==1:raise
            time.sleep(.5)
def online(item,cat):
    best=None;errors=[]
    for row in urls(item,cat):
        try:
            raw=fetch(row['url'])
            with Image.open(io.BytesIO(raw)) as im:
                im.load();w,h=im.size
                if min(w,h)<100 or not .25<=w/h<=3:raise ValueError('resolucion/aspecto')
                score=(-row.get('rank',9),min(w/384,h/268),w*h)
                if best is None or score>best[0]:
                    best=(score,render(im),{'estado':'ORIGINAL_ADAPTADA','titulo':row['title'],'url':row['url'],'ancho_original':w,'alto_original':h,'sha256_fuente':sha(raw)})
        except Exception as e:errors.append({'url':row['url'],'error':str(e)})
    if best:return best[1],dict(best[2],intentos=errors)
    return None,{'intentos':errors}
def make_zip(root,items):
    out=root/'CARATULAS_SNES_SPOOKYFLOW.zip'
    with tempfile.NamedTemporaryFile(dir=root,suffix='.zip',delete=False) as f:q=Path(f.name)
    try:
        with zipfile.ZipFile(q,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
            for it in items:
                n=it['salida'];b=read_valid(root/'COVERS'/n)
                if b is None:raise ValueError('Falta PNG: '+n)
                z.writestr(n,b)
        with zipfile.ZipFile(q) as z:
            if len(z.namelist())!=len(items) or z.testzip():raise ValueError('ZIP invalido')
        os.replace(q,out)
    finally:
        if q.exists():q.unlink()
def run(root,update=False):
    items=manifest(root);cov=root/'COVERS';cov.mkdir(exist_ok=True)
    provenance=load(root/'PROCEDENCIA.json',{});cat=load(root/'CATALOGO_PORTADAS.json',[])
    backup=root/'CARATULAS_SNES_SPOOKYFLOW.zip';rep=[];todo=[]
    identity=load(root/'IDENTIDAD_ROMS.json',{})
    known={}
    for row in identity.get('roms',[]):
        if row.get('estado')=='SHA1_EXACTO' and row.get('titulo_catalogo'):
            known.setdefault(row['portada'],set()).add(row['titulo_catalogo'])
    conflicts={n for n,v in identity.get('grupos',{}).items() if v=='CONFLICTO_NO_RESUELTO'}
    for it in items:
        n=it['salida'];b=read_valid(cov/n)
        if b is None and backup.is_file():
            try:
                with zipfile.ZipFile(backup) as z:b=z.read(n)
                if not valid(b):b=None
                if b is not None:atomic(cov/n,b)
            except Exception:b=None
        prev=provenance.get(n,{})
        if b is None or (update and str(prev.get('estado','')).startswith('PERSONALIZADA')):
            todo.append((it,b,prev))
        else:
            state=prev.get('estado','EXISTENTE')
            if prev.get('sha256') and prev['sha256']!=sha(b):state='EXISTENTE_MODIFICADA'
            rep.append(dict(nombre=n,estado=state,roms=len(it['roms']),sha256=sha(b),detalle=prev.get('titulo','')))
    def fix(triple):
        it,b,prev=triple;n=it['salida']
        # Do not try ambiguous ROM identity based on a guessed alias.
        titles=known.get(n,set())
        verified=bool(titles) and n not in conflicts and len({key(x) for x in titles})==1
        if update and verified:
            # Use only the SHA1-verified title, not potentially misleading file aliases.
            title=sorted(titles)[0]
            data,info=online(dict(it,nombre=title,fuentes=[]),cat)
            if data is not None:info['identidad']='SHA1_EXACTO: '+title
        elif update and (prev.get('bloqueo_identidad') or n in conflicts):data,info=None,{'intentos':[]}
        else:data,info=online(it,cat) if update else (None,{'intentos':[]})
        if data is not None:
            b=data;prev=info
        elif b is None:
            b=custom(n);prev=dict(info,estado='PERSONALIZADA',titulo=it['nombre'],motivo='sin original autentica verificada o sin respaldo')
        else:prev=dict(prev,**info)
        atomic(cov/n,b);prev['sha256']=sha(b)
        print(prev['estado'],n,flush=True)
        return n,prev,dict(nombre=n,estado=prev['estado'],roms=len(it['roms']),sha256=sha(b),detalle=prev.get('titulo',''))
    with ThreadPoolExecutor(max_workers=6) as pool:
        for n,prev,row in pool.map(fix,todo):
            provenance[n]=prev;rep.append(row)
    if len(rep)!=477 or sum(x['roms'] for x in rep)!=479:raise ValueError('Cobertura incompleta')
    save_json(root/'PROCEDENCIA.json',provenance)
    report=io.StringIO(newline='')
    w=csv.DictWriter(report,fieldnames=['nombre','estado','roms','sha256','detalle']);w.writeheader();w.writerows(sorted(rep,key=lambda x:x['nombre'].casefold()))
    atomic(root/'RESULTADOS_477.csv',report.getvalue().encode('utf-8-sig'))
    make_zip(root,items)
    print('VERIFICADO: 479/479 ROM asignadas, 477/477 PNG 384x268. ZIP listo.')
    print('Personalizadas:',sum(x['estado'].startswith('PERSONALIZADA') for x in rep))
    return rep
def rom_fingerprints(b):
    raw=hashlib.sha1(b).hexdigest().upper()
    if len(b)%32768==512:b=b[512:];header=512
    else:header=0
    title='';best=-1
    for off in (0x7fc0,0xffc0,0x40ffc0):
        if off+32>len(b):continue
        h=b[off:off+32];t=h[:21].rstrip(b'\x00 ')
        score=sum(32<=v<=126 for v in t)-sum(v<32 for v in t)*2
        if (int.from_bytes(h[28:30],'little')^int.from_bytes(h[30:32],'little'))==65535:score+=20
        if score>best and score>=12:best=score;title=t.decode('ascii',errors='replace')
    return {'sha1_archivo':raw,'sha1_rom':hashlib.sha1(b).hexdigest().upper(),'crc32':f'{zlib.crc32(b)&0xffffffff:08X}','bytes_rom':len(b),'cabecera_copiador':header,'titulo_interno':title}
def load_dat(root):
    shaidx={};crcidx={}
    for p in root.glob('Nintendo - *.dat'):
        for block in re.split(r'(?m)^game\s*\(',p.read_text(encoding='utf-8-sig',errors='replace'))[1:]:
            name=re.search(r'(?m)^\s*name "([^"\r\n]+)"',block)
            if not name:continue
            for rom in re.finditer(r'\brom\s*\([^\r\n]*?\bsize\s+(\d+)\s+crc\s+([0-9A-Fa-f]{8})\s+md5\s+[0-9A-Fa-f]+\s+sha1\s+([0-9A-Fa-f]{40})',block):
                # SHA-1 exact wins; CRC alone never asserts identity.
                shaidx[rom[3].upper()]=name[1];crcidx.setdefault((rom[2].upper(),int(rom[1])),set()).add(name[1])
    return shaidx,crcidx
def read_rom(p):
    if p.suffix.lower()=='.zip':
        with zipfile.ZipFile(p) as z:
            entries=[x for x in z.infolist() if not x.is_dir() and Path(x.filename).suffix.lower() in ROM_EXT-{'.zip'}]
            if len(entries)!=1:raise ValueError('ZIP ambiguo: '+str(len(entries))+' ROM internas')
            e=entries[0]
            if e.file_size>MAX_ROM:raise ValueError('ROM demasiado grande')
            return z.read(e),e.filename
    if p.stat().st_size>MAX_ROM:raise ValueError('ROM demasiado grande')
    return p.read_bytes(),p.name
def scan(root,folder):
    items=manifest(root);shaidx,crcidx=load_dat(root);rows=[];groups={}
    files={}
    for p in folder.rglob('*'):
        if p.is_file() and p.suffix.lower() in ROM_EXT:files.setdefault(p.name.casefold(),[]).append(p)
    for it in items:
        n=it['salida'];group=[]
        for r in it['roms']:
            row={'rom':r,'portada':n,'estado':'NO_ENCONTRADA'}
            paths=files.get(r.casefold(),[])
            try:
                if len(paths)>1:raise ValueError('multiples archivos con el mismo nombre')
                if len(paths)==1:
                    p=paths[0];b,member=read_rom(p);row.update(rom_fingerprints(b),ruta=str(p),miembro=member)
                    title=shaidx.get(row['sha1_rom'])
                    crc_titles=sorted(crcidx.get((row['crc32'],row['bytes_rom']),set()))
                    row.update(estado='SHA1_EXACTO' if title else 'CRC_CANDIDATO' if crc_titles else 'ROM_NO_CATALOGADA',titulo_catalogo=title or '',candidatos_crc=crc_titles)
            except Exception as e:row.update(estado='REVISAR',error=str(e))
            rows.append(row);group.append(row)
        if len(group)>1:
            hashes=[x.get('sha1_rom') for x in group]
            titles=[x.get('titulo_catalogo') for x in group]
            if all(hashes) and len(set(hashes))==1:status='DUPLICADO_BINARIO'
            elif all(titles) and len({key(x) for x in titles})==1:status='MISMO_TITULO_CATALOGADO'
            else:status='CONFLICTO_NO_RESUELTO'
            groups[n]=status
    save_json(root/'IDENTIDAD_ROMS.json',{'total':len(rows),'grupos':groups,'roms':rows})
    print('Identidad ROM:',len(rows),'entradas; grupos:',groups)
    print('No se han modificado ROMs ni nombres. Revisar IDENTIDAD_ROMS.json.')
def selftest():
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)
        for dims in ((240,440),(1200,800),(400,400)):
            assert valid(render(Image.new('RGB',dims,(120,70,40))))
        assert valid(custom('Ranma ½ (ESP-1).png'))
        assert sha(custom('A.png'))!=sha(custom('B.png'))
        assert not valid(b'not PNG')
        assert not valid(png(Image.new('RGB',SIZE))[:-100])
        b=b'A'*32768
        assert rom_fingerprints(b)['sha1_rom']==rom_fingerprints(b'\0'*512+b)['sha1_rom']
        p1=p/'sample.zip'
        with zipfile.ZipFile(p1,'w') as z:z.writestr('game.sfc',b)
        assert read_rom(p1)[0]==b
        with zipfile.ZipFile(p1,'a') as z:z.writestr('other.sfc',b)
        try:read_rom(p1)
        except ValueError:pass
        else:raise AssertionError('ambiguous ZIP')
        atomic(p/'a.png',custom('Test.png'));assert read_valid(p/'a.png')
        test=rom_fingerprints(b)
        dat='game (\n name "Test Game (USA)"\n rom ( name "Test Game (USA).sfc" size '+str(len(b))+' crc '+test['crc32']+' md5 '+hashlib.md5(b).hexdigest()+' sha1 '+test['sha1_rom']+' )\n)\n'
        (p/'Nintendo - test.dat').write_text(dat,encoding='utf8')
        sh,cr=load_dat(p)
        assert sh[test['sha1_rom']]=='Test Game (USA)'
        assert 'Test Game (USA)' in cr[(test['crc32'],len(b))]
    print('SELFTEST OK: formato, personalizacion, integridad, atomicidad, SHA1 normalizado, ZIP ROM, conflicto')
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent);ap.add_argument('--update',action='store_true');ap.add_argument('--roms',type=Path);ap.add_argument('--scan-interactive',action='store_true');ap.add_argument('--self-test',action='store_true');a=ap.parse_args()
    if a.self_test:selftest();return
    if a.scan_interactive:a.roms=Path(input('Ruta de carpeta ROMs: ').strip().strip('"'))
    if a.roms:
        if not a.roms.is_dir():raise ValueError('Carpeta ROM no existe')
        scan(a.root,a.roms)
    else:run(a.root,a.update)
if __name__=='__main__':
    try:main()
    except Exception as e:print('ERROR:',e,file=sys.stderr);sys.exit(1)
