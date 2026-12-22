from __future__ import annotations
from dataclasses import dataclass, replace
from pathlib import Path
import pymupdf as pdf

HOME = Path(__file__).resolve().parent
pdf.TOOLS.set_small_glyph_heights(True)

@dataclass
class Region:
    text: str
    box: pdf.Rect
    origin: tuple
    size: float = 12
    font: str = 'Helvetica'
    flags: int = 0
    color: int = 0
    kind: str = 'Text'
    rows: tuple = ()
    leading: float = 0
    paper: tuple = (1,1,1)
    angle: bool = False


def regions(page,paragraph=False):
    result=[]
    for b in page.get_text('dict',flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)['blocks']:
        start=len(result)
        for line in b.get('lines',[]):
            for s in line['spans']:
                if not s['text'].strip() or not s.get('alpha',255): continue
                box=pdf.Rect(s['bbox'])
                if re.search('[\u0590-\u0fff]',s['text']):
                    for tr in page.get_texttrace():
                        bound=pdf.Rect(tr['bbox'])
                        if (tr['font']==s['font'] and abs(bound.y0-box.y0)<.4 and
                            abs(bound.x0-box.x0)<.4 and len(tr['chars'])==1 and len(s['text'])>1):
                            for tail in page.get_texttrace():
                                end=pdf.Rect(tail['bbox'])
                                if tail['font']==s['font'] and abs(end.y0-box.y0)<.4 and abs(end.x0-bound.x1)<.5:
                                    box|=end
                result.append(Region(s['text'],box,s['origin'],s['size'],s['font'],s['flags'],s['color'],
                                     rows=(box,),angle=line['dir'][0]<.9999))
        if paragraph: result[start:]=group_rows(result[start:])
    return result


def group_rows(items):
    grouped=[]
    for item in items:
        if grouped:
            prev=grouped[-1]
            step=(item.origin[1]-prev.origin[1])/len(prev.rows)
            if (not item.angle and not prev.angle and item.font==prev.font and item.color==prev.color
                and abs(item.size-prev.size)<(prev.size*.27 if item.kind=='OCR' else .4)
                and abs(item.box.x0-prev.box.x0)<item.size*1.6
                and item.size*.86<step<item.size*1.85 and item.box.y0>=prev.box.y1-.18*item.size):
                grouped[-1]=replace(prev,box=prev.box|item.box,rows=prev.rows+item.rows,
                                  leading=step,text=prev.text.rstrip()+' '+item.text.lstrip())
                continue
        grouped.append(item)
    return grouped


def erase(page,r):
    if r.kind=='New': return
    if r.angle: raise ValueError('Rotated text runs are read-only. Try an upright scan.')
    if any(a.type[0]==pdf.PDF_ANNOT_REDACT for a in page.annots()):
        raise ValueError('Resolve pending redactions on this page first.')
    if r.kind=='OCR':
        for box in r.rows:
            page.add_redact_annot(box+(-.8,-.6,.8,.6),fill=r.paper,cross_out=False)
        page.apply_redactions(images=2,graphics=0)
        return
    for box in r.rows:
        dy=box.height*.38
        dx=min(.2,box.width*.1)
        page.add_redact_annot(box+(dx,dy,-dx,-dy),fill=False,cross_out=False)
    page.apply_redactions(images=0,graphics=0)


import io, os, re, html, hashlib
from functools import lru_cache
from fontTools.ttLib import TTFont

BASE = list(dict.fromkeys(pdf.Base14_fontdict.values()))[:12]
BENGALI = HOME/'fonts'/'NotoSansBengali-Regular.ttf'

def key(name):
    name=re.sub(r'^[A-Z]{6}\+', '', name)
    return re.sub(r'(psmt|mt|regular)$','',re.sub('[^a-z0-9]','',name.lower()))


def metadata(src):
    with TTFont(src,lazy=True,fontNumber=0) as f:
        names = [f['name'].getDebugName(i) or '' for i in (4,6)]
        limits = getattr(f.get('OS/2'),'fsType',0)
        return names, not (limits & (2|256|512))


@lru_cache(maxsize=1)
def installed():
    result={}
    for folder in (HOME/'fonts',Path(os.getenv('WINDIR','C:/Windows'))/'Fonts',
                   Path(os.getenv('LOCALAPPDATA',''))/'Microsoft/Windows/Fonts'):
        for path in folder.glob('*'):
            if path.suffix.lower() not in ('.ttf','.otf'): continue
            try:
                names,allowed=metadata(str(path))
                if allowed and names[0]: result[names[0]]=(path,names)
            except Exception: continue
    return result


@dataclass
class Face:
    name: str
    font: pdf.Font
    raw: bytes | None
    source: str

    def supports(self,text):
        return all((self.raw or ord(c)<256) and self.font.has_glyph(ord(c)) for c in set(text)
                   if not c.isspace() and c not in '\u200c\u200d')

    @property
    def label(self): return self.source+' · '+self.name


def face_of(name,source,raw=None):
    ft=pdf.Font(fontbuffer=raw) if raw else pdf.Font(name)
    return Face(name,ft,raw,source)


def restore_subset(page,target,raw):
    # Some PDF subsets only retain glyph indices. Use observed Unicode pairs only.
    from fontTools.ttLib import newTable
    from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
    with TTFont(io.BytesIO(raw)) as tt:
        if 'cmap' in tt or 'glyf' not in tt: return raw
        pairs={}
        for span in page.get_texttrace():
            if key(span['font'])!=target: continue
            for u,gid,*_ in span['chars']:
                if 0<gid<tt['maxp'].numGlyphs and 31<u<65533:
                    pairs[32 if u==160 else u]=tt.getGlyphName(gid)
        if not pairs: return raw
        cm=tt['cmap']=newTable('cmap'); cm.tableVersion=0
        table=CmapSubtable.newSubtable(4); table.platformID=3; table.platEncID=1
        table.language=0; table.cmap=pairs; cm.tables=[table]
        stream=io.BytesIO(); tt.save(stream); return stream.getvalue()


def choose(page,r,text,choice=''):
    target=key(r.font)
    if choice:
        if choice in BASE: face=face_of(choice,'Selected')
        else:
            path=installed()[choice][0] if choice in installed() else Path(choice)
            names,ok=metadata(str(path))
            if not ok: raise ValueError('This font restricts embedding. Choose another font.')
            face=face_of(names[0],'Selected',path.read_bytes())
        if face.supports(text): return face
        raise ValueError('The chosen font lacks characters. Choose Automatic or a different font.')
    for ref,ext,kind,name,*_ in page.get_fonts(full=True):
        if not ref or ext not in ('otf','ttf'): continue
        try:
            raw=page.parent.extract_font(ref)[3]
            names,ok=metadata(io.BytesIO(raw))
            if not ok or target not in [key(n) for n in names+[name]]: continue
            raw=restore_subset(page,target,raw)
            face=face_of(r.font,'Embedded',raw)
            if face.supports(text): return face
        except Exception: continue
    if r.font in BASE:
        face=face_of(r.font,'PDF standard' if r.kind!='OCR' else 'Estimated')
        if face.supports(text): return face
    for family,(path,names) in installed().items():
        if target not in [key(n) for n in names]: continue
        face=face_of(family,'Installed' if r.kind!='OCR' else 'Estimated',path.read_bytes())
        if face.supports(text): return face
    if re.search('[\u0980-\u09ff]',text):
        face=face_of('Noto Sans Bengali','Substitute',BENGALI.read_bytes())
        if face.supports(text): return face
        collection=Path(os.getenv('WINDIR','C:/Windows'))/'Fonts'/'Nirmala.ttc'
        if collection.exists() and metadata(str(collection))[1]:
            with TTFont(str(collection),fontNumber=0) as tt:
                buf=io.BytesIO();tt.save(buf)
            face=face_of('Nirmala UI','Substitute',buf.getvalue())
            if face.supports(text): return face
    group=0 if r.flags&8 else 8 if r.flags&4 else 4
    # Base-14 order is regular / slanted / bold / bold slanted.
    face=face_of(BASE[group+bool(r.flags&2)+2*bool(r.flags&16)],'Substitute')
    if face.supports(text): return face
    for family,(path,names) in installed().items():
        try:
            with TTFont(str(path),lazy=True) as f:
                if not set(map(ord,text.strip())) <= set(f.getBestCmap() or {}): continue
            face=face_of(family,'Substitute',path.read_bytes())
            if face.supports(text): return face
        except Exception: continue
    raise ValueError('Missing glyphs. Load a TTF or OTF with the needed characters.')


def register(page,name,face):
    ref=page.insert_font(fontname=name,fontbuffer=face.raw)
    # Fonts sharing a space and nonbreaking space glyph need an unambiguous PDF mapping.
    doc=page.parent
    space=face.font.has_glyph(32)
    if space and space==face.font.has_glyph(160):
        kind,value=doc.xref_get_key(ref,'ToUnicode')
        if kind=='xref':
            cmap=int(value.split()[0]); raw=doc.xref_stream(cmap)
            old=f'<{space:04x}> <00a0>'.encode()
            if old in raw.splitlines():doc.update_stream(cmap,raw.replace(b'\n'+old+b'\n',b'\n'+old[:-6]+b'<0020>\n'))


def draw(page,face,position,text,size,color):
    if re.search('[\u0590-\u0fff\u1780-\u17ff]',text):
        archive=pdf.Archive(); archive.add(face.raw,'face.ttf')
        css=('@font-face {font-family:custom;src:url(face.ttf);}'
             f'* {{font-family:custom,sans-serif;font-size:{size}pt; margin:0;padding:0;color:#{color:06x};}}')
        x,y=position
        rect=pdf.Rect(x,y-size,page.cropbox.width,y+size*1.2)
        prior={x[0] for x in page.get_xobjects()}
        space,scale=page.insert_htmlbox(rect,html.escape(text),css=css,archive=archive,scale_low=1)
        if space<0: raise ValueError('Shaped text does not fit. Reduce the size.')
        # Keep logical Unicode in reading order even for reordered vowel signs.
        doc=page.parent
        for ref,_,parent,_ in page.get_xobjects():
            if not parent or ref in prior: continue
            raw=doc.xref_stream(ref)
            m=re.search(rb'\[<([A-Fa-f0-9]{4})',raw)
            if not m or b'TJ' not in raw[m.end():]: continue
            logical=text.encode('utf-16be').hex().encode()
            lead=(b'/Span << /ActualText <FEFF'+logical+b'> >> BDC <'+m[1]+
                  b'> Tj EMC /Span << /ActualText <> >> BDC [<')
            last=raw.rindex(b'TJ')+2
            doc.update_stream(ref,raw[:m.start()]+lead+raw[m.end():last]+b' EMC '+raw[last:])
    else:
        name='EF'+hashlib.sha256(face.raw).hexdigest()[:16] if face.raw else face.name
        if face.raw: register(page,name,face)
        page.insert_text(position,text,fontsize=size,fontname=name,color=pdf.sRGB_to_pdf(color))


def available(page,r,others):
    end=page.cropbox.width-2
    for other in others:
        if other.box.x0>=r.box.x1-.25 and other.box.y0<r.box.y1 and other.box.y1>r.box.y0:
            end=min(end,other.box.x0-1)
    if len(r.rows)>1: end=min(end,r.box.x1+1)
    return max(r.box.width,end-r.origin[0])


def layout(face,text,r,size,width,mode,align):
    limit=width+.25
    def length(s): return face.font.text_length(s,fontsize=size)
    lines=[]
    if mode=='Fit':
        longest=max(length(s) for s in text.split('\n'))
        if longest>width: size*=width/longest
        if size<3: raise ValueError('Text would be too small. Widen the box or wrap instead.')
    for source in text.split('\n'):
        if length(source)<=limit:
            lines.append(source); continue
        line=''
        for token in re.findall(r'\S+\s*|^\s+',source):
            if line and length((line+token).rstrip())>limit:
                lines.append(line.rstrip()); line=''
            if length(token.rstrip())>limit:
                if re.search('[\u0590-\u0fff]',token): raise ValueError('Word too wide. Increase width or use Fit.')
                for char in token:
                    if length(line+char)>limit:
                        if not line: raise ValueError('Box too narrow for a character.')
                        lines.append(line); line=''
                    line+=char
            else: line+=token
        lines.append(line.rstrip())
    gap=size*(r.leading/r.size if r.leading else 1.24)
    factor={'Left':0,'Center':.5,'Right':1}[align]
    return [(r.origin[0]+(width-length(s))*factor,r.origin[1]+i*gap,s,length(s),size)
            for i,s in enumerate(lines) if s.strip()]


def edited(data,index,r,text,choice='',size=None,color=None,width=None,mode='Wrap',align='Left',others=None):
    text=text.replace('\t','    ').replace('\r','')
    with pdf.open(stream=data,filetype='pdf') as doc:
        page=doc[index]
        if others is None: others=regions(page)
        face=choose(page,r,text,choice) if text.strip() else None
        lines=layout(face,text,r,size or r.size,width or available(page,r,others),mode,align) if face else []
        for x,y,s,w,pt in lines:
            ink=pdf.Rect(x+.25,y-.73*pt,x+w-.25,y+.15*pt)
            if ink.x0<0 or ink.y0<0 or ink.x1>page.cropbox.width or ink.y1>page.cropbox.height:
                raise ValueError('Text would leave the page. Reduce size or width.')
            for neighbor in others:
                if neighbor is r or neighbor.box in r.rows or neighbor.rows==r.rows: continue
                area=ink & neighbor.box
                if area.width>.65 and area.height>min(pt,neighbor.size)*.12:
                    raise ValueError('Text would overlap another line. Use Fit, widen the box or reduce size.')
        erase(page,r)
        for x,y,s,w,pt in lines: draw(page,face,(x,y),s,pt,r.color if color is None else color)
        info=(f'{face.label}  •  {lines[0][-1]:.1f} pt  •  {len(lines)} line(s)' if lines else 'Deleted')
        return doc.tobytes(garbage=3,deflate=True),info
from PIL import Image, ImageChops, ImageOps, ImageStat
import statistics


def ocr(page,lang='eng'):
    if page.rotation: raise ValueError('OCR needs upright pages. Rotate the source to an upright scan first.')
    dpi=min(300,int(72*(16_000_000/page.rect.get_area())**.5))
    if dpi<72: raise ValueError('Page too large for OCR. Use a smaller scan.')
    native=regions(page)
    tp=page.get_textpage_ocr(language=lang,full=True,dpi=dpi,tessdata=str(HOME/'tessdata'))
    result=[]
    for b in tp.extractDICT()['blocks']:
        for line in b.get('lines',[]):
            text='';right=None
            for span in line['spans']:
                gap=span['bbox'][0]-right if right is not None else 0
                if gap>span['size']*.16 and not text.endswith(' ') and not span['text'].startswith(' '):text+=' '
                text+=span['text'];right=span['bbox'][2]
            text=text.strip()
            box=pdf.Rect(line['bbox'])
            if not text or min(box.width,box.height)<1: continue
            if any((box & t.box).get_area()>.45*min(t.box.get_area(),box.get_area()) for t in native): continue
            pt=statistics.median(s['size'] for s in line['spans'])
            result.append(Region(text,box,(box.x0,box.y1-.18*pt),pt,'Helvetica',kind='OCR',rows=(box,)))
    return result


def raster(page,box,zoom):
    pix=page.get_pixmap(clip=box,matrix=pdf.Matrix(zoom,zoom),alpha=False,annots=False)
    return Image.frombytes('RGB',(pix.width,pix.height),pix.samples)


def match_scan(page,r):
    # Compare the ink silhouettes, not raw OCR font sizes (synthetic GlyphLessFont).
    zone=(r.box+(-1,-1,1,1)) & page.rect
    z=min(4,2500/zone.width,500/zone.height)
    image=raster(page,zone,z)
    paper=ImageStat.Stat(image).median
    diff=ImageChops.difference(image,Image.new('RGB',image.size,tuple(paper))).convert('L')
    contrast=diff.getextrema()[1]
    inkbox=diff.point(lambda p:255 if p>contrast*.32 else 0).getbbox()
    if not inkbox or contrast<20: return r
    fg=ImageStat.Stat(image,mask=diff.point(lambda p:255 if p>contrast*.81 else 0)).median
    color=(fg[0]<<16)|(fg[1]<<8)|fg[2]
    patch=diff.crop(inkbox); ratio=patch.width/patch.height
    dims=(min(960,max(18,int(42*ratio))),42)
    target=ImageOps.autocontrast(patch.resize(dims))
    left=zone.x0+inkbox[0]/z; top=zone.y0+inkbox[1]/z
    r=replace(r,paper=tuple(c/255 for c in paper),color=color)
    if any(ord(c)>255 for c in r.text):
        return replace(r,size=round(patch.height/z*1.22,2),origin=(left,top+patch.height/z*.88))
    best=1e6; winner=r
    for name in BASE:
        font=pdf.Font(name); pt=min(44,2400/max(1,font.text_length(r.text,fontsize=1)))
        with pdf.open() as tmp:
            p=tmp.new_page(width=font.text_length(r.text,fontsize=pt)+60,height=120)
            p.insert_text((25,80),r.text,fontname=name,fontsize=pt)
            im=ImageOps.invert(raster(p,p.rect,1).convert('L'))
        bound=im.point(lambda c:255 if c>80 else 0).getbbox()
        if not bound: continue
        crop=im.crop(bound)
        error=ImageStat.Stat(ImageChops.difference(target,crop.resize(dims))).mean[0]
        error+=min(60,abs(1-crop.width/crop.height/ratio)*70)
        if error<best:
            best=error; scale=patch.width/z/crop.width
            origin=(max(0,left-(bound[0]-25)*scale),top+(80-bound[1])*scale)
            winner=replace(r,font=name,origin=origin,size=round(pt*scale,2),
                           flags=(16 if 'Bold' in name else 0)|(4 if 'Times' in name else 0))
    return winner


def searchable(data,scans):
    with pdf.open(stream=data) as doc:
        for i,items in scans.items():
            p=doc[i]
            existing=p.get_text('words')
            for r in items:
                if any(pdf.Rect(w[:4]).intersects(r.box) for w in existing): continue
                face=choose(p,r,r.text); size=r.size
                name=face.name
                if face.raw:
                    name='OCR'+hashlib.sha256(face.raw).hexdigest()[:16]
                    register(p,name,face)
                length=face.font.text_length(r.text,fontsize=size)
                anchor=pdf.Point(r.origin)
                p.insert_text(anchor,r.text,fontsize=size,fontname=name,render_mode=3,
                              morph=(anchor,pdf.Matrix(r.box.width/max(.01,length),1)))
        return doc.tobytes(garbage=3,deflate=True)
