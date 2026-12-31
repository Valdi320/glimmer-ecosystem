"""Pure bounded document formats adapted from native Glimmer."""
import io,math,re,zipfile,zlib
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
def validate_text(t,limit):
    if not isinstance(t,str) or len(t)>limit or any(not (x in '\r\n\t' or 32<=ord(x)<=0xD7FF or 0xE000<=ord(x)<=0xFFFD or 0x10000<=ord(x)<=0x10FFFF) for x in t):raise ValueError('Texto inválido o demasiado largo.')
    return t
def pack(parts):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        for name,value in parts.items():
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,value)
    return b.getvalue()
REL='http://schemas.openxmlformats.org/package/2006/relationships'
TYPE='http://schemas.openxmlformats.org/package/2006/content-types'
OFF='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
XML='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
def rootrels(target):
    return XML+f'<Relationships xmlns="{REL}"><Relationship Id="rId1" Type="{OFF}/officeDocument" Target="{target}"/></Relationships>'
def docx_bytes(title,paragraphs):
    validate_text(title,500)
    if not isinstance(paragraphs,list) or not 1<=len(paragraphs)<=200:raise ValueError('Entre 1 y 200 párrafos.')
    if sum(len(validate_text(x,10000)) for x in paragraphs)>100000:raise ValueError('Documento demasiado largo.')
    def para(t,heading=False):
        prop='<w:rPr><w:b/><w:sz w:val="36"/></w:rPr>' if heading else '<w:rPr><w:sz w:val="22"/></w:rPr>'
        return '<w:p><w:r>'+prop+'<w:t xml:space="preserve">'+escape(t)+'</w:t></w:r></w:p>'
    body=para(title,True)+''.join(para(line) for p in paragraphs for line in p.splitlines() or [''])
    return pack({'[Content_Types].xml':XML+f'<Types xmlns="{TYPE}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
    '_rels/.rels':rootrels('word/document.xml'),'word/document.xml':XML+'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+body+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134"/></w:sectPr></w:body></w:document>'})
def col(i):
    out=''
    while i:
        i,r=divmod(i-1,26);out=chr(65+r)+out
    return out
def xlsx_bytes(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=1000:raise ValueError('Entre 1 y 1000 filas.')
    cells=[];maxcol=0;total_text=0
    for i,row in enumerate(rows,1):
        if not isinstance(row,list) or not 1<=len(row)<=50:raise ValueError('Hasta 50 columnas.')
        maxcol=max(maxcol,len(row));vals=[]
        for j,v in enumerate(row,1):
            ref=col(j)+str(i)
            if type(v) in (int,float) and math.isfinite(v) and (type(v) is float or abs(v)<=999999999999999):vals.append(f'<c r="{ref}"><v>{v}</v></c>')
            elif type(v)==bool:vals.append(f'<c r="{ref}" t="b"><v>{int(v)}</v></c>')
            elif v is None:continue
            else:
                t=validate_text(v,2000);total_text+=len(t)
                if total_text>100000:raise ValueError('Spreadsheet text budget exceeded.')
                # All nonnumeric content is an inline literal, never a formula.
                vals.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(t)}</t></is></c>')
        cells.append(f'<row r="{i}">'+''.join(vals)+'</row>')
    ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    return pack({'[Content_Types].xml':XML+f'<Types xmlns="{TYPE}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
    '_rels/.rels':rootrels('xl/workbook.xml'),'xl/workbook.xml':XML+f'<workbook xmlns="{ns}" xmlns:r="{OFF}"><sheets><sheet name="Datos" sheetId="1" r:id="rId1"/></sheets></workbook>',
    'xl/_rels/workbook.xml.rels':XML+f'<Relationships xmlns="{REL}"><Relationship Id="rId1" Type="{OFF}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
    'xl/worksheets/sheet1.xml':XML+f'<worksheet xmlns="{ns}"><dimension ref="A1:{col(maxcol)}{len(rows)}"/><sheetData>'+''.join(cells)+'</sheetData></worksheet>'})
def pdf_bytes(title,paragraphs):
    validate_text(title,500)
    if not isinstance(paragraphs,list) or not 1<=len(paragraphs)<=200:raise ValueError('Entre 1 y 200 párrafos.')
    if sum(len(validate_text(x,10000)) for x in paragraphs)>100000:raise ValueError('Document text budget exceeded.')
    # Las bibliotecas de tipografía del sistema sólo se cargan al crear PDF.
    try:
        import cairo,gi
        gi.require_version('Pango','1.0');gi.require_version('PangoCairo','1.0')
        from gi.repository import Pango,PangoCairo
    except (ImportError,ValueError) as exc:raise ValueError('PDF requiere Cairo y Pango del sistema.') from exc
    data=io.BytesIO()
    surface=cairo.PDFSurface(data,595,842)
    surface.set_metadata(cairo.PDF_METADATA_TITLE,title)
    ctx=cairo.Context(surface)
    scale=Pango.SCALE
    attributes=Pango.AttrList()
    attributes.insert(Pango.attr_insert_hyphens_new(False))
    def layout(text,size,bold=False):
        font=Pango.FontDescription()
        font.set_family('Noto Sans,Noto Sans CJK JP,Noto Sans CJK KR')
        font.set_absolute_size(size*scale)
        if bold:font.set_weight(Pango.Weight.BOLD)
        box=PangoCairo.create_layout(ctx)
        box.set_font_description(font);box.set_attributes(attributes)
        box.set_width(487*scale);box.set_wrap(Pango.WrapMode.WORD_CHAR)
        box.set_text(text,-1)
        if box.get_unknown_glyphs_count():raise ValueError('Faltan glifos para este PDF. El formato DOCX conserva el texto.')
        return box
    number=1;y=48;lines=0
    def finish_page(more):
        nonlocal number,y
        if more or number>1:
            ctx.set_source_rgb(.78,.83,.85);ctx.rectangle(54,780,487,.7);ctx.fill()
            ctx.set_source_rgb(.31,.39,.45)
            footer=layout(f'Página {number}',9);footer.set_alignment(Pango.Alignment.RIGHT)
            ctx.move_to(54,790);PangoCairo.show_layout(ctx,footer)
        ctx.show_page();number+=1;y=48
    for i,text in enumerate([title,*paragraphs]):
        if not i and not text:continue
        box=layout(validate_text(text,10000),11 if i else 21,not i)
        count=box.get_line_count()
        lines+=count+1
        if lines>1300:raise ValueError('PDF demasiado largo.')
        it=box.get_iter()
        for j in range(count):
            rect=it.get_line_extents()[1]
            height=rect.height/scale
            # Mantener juntas las dos primeras y las dos últimas líneas si caben.
            keep=2 if count>1 and j in (0,count-2) else 1
            if y+keep*(height+2)>767:finish_page(True)
            ctx.set_source_rgb(*((.12,.18,.23) if i else (.06,.26,.34)))
            ctx.move_to(54+rect.x/scale,y+(it.get_baseline()-rect.y)/scale)
            PangoCairo.show_layout_line(ctx,it.get_line_readonly())
            y+=height+2
            it.next_line()
        y+=7 if i else 14
    finish_page(False);surface.finish()
    return data.getvalue()
EXTRACT_LIMIT=100000
def _office_text(z,extension):
    def xml(name):
        info=z.getinfo(name)
        if info.file_size>4*1024*1024:raise ValueError('XML demasiado grande.')
        data=z.read(info).decode('utf-8-sig',errors='strict')
        if '<!DOCTYPE' in data.upper() or '<!ENTITY' in data.upper():raise ValueError('XML activo rechazado.')
        return ET.fromstring(data)
    if extension=='.docx':
        tree=xml('word/document.xml')
        paragraphs=(''.join(n.text or '' for n in row.iter() if n.tag.endswith('}t'))
                    for row in tree.iter() if row.tag.endswith('}p'))
        return '\n'.join(paragraphs)
    names=sorted(n for n in z.namelist() if re.fullmatch(r'xl/worksheets/sheet\d+\.xml',n))
    if not names:raise ValueError('No se encontraron hojas de cálculo legibles.')
    shared=[]
    if 'xl/sharedStrings.xml' in z.namelist():
        shared=[''.join(t.text or '' for t in x.iter() if t.tag.endswith('}t')) for x in xml('xl/sharedStrings.xml') if x.tag.endswith('}si')]
    # Una sola cadena compartida puede repetirse en miles de celdas.
    out=io.StringIO()
    partial=len(names)>5
    for name in names[:5]:
        out.write(name+'\n')
        rows=(node for node in xml(name).iter() if node.tag.endswith('}row'))
        for i,row in enumerate(rows):
            if i>=100:partial=True;break
            for j,cell in enumerate(row):
                if j>=50:partial=True;break
                value=''.join(n.text or '' for n in cell.iter() if n.tag.endswith(('}t','}v')))
                if cell.get('t')=='s':
                    if not value.isdecimal() or int(value)>=len(shared):raise ValueError('Referencia de texto de celda inválida.')
                    value=shared[int(value)]
                if j:out.write(' | ')
                out.write(cell.get('r','')+': ')
                out.write(value[:max(0,EXTRACT_LIMIT+1-out.tell())])
                if out.tell()>EXTRACT_LIMIT:return out.getvalue()
            out.write('\n')
    notice='[EXTRACCIÓN INCOMPLETA. Hasta 5 hojas, 100 filas por hoja y 50 columnas por fila.]\n' if partial else ''
    return notice+out.getvalue().removesuffix('\n')
