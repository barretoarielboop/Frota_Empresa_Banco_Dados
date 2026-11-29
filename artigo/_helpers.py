# ------------------------------------------------------------------ XML helpers
TNR = '<w:rFonts w:ascii="Times New Roman" w:cs="Times New Roman" w:eastAsia="Times New Roman" w:hAnsi="Times New Roman"/>'
ARIAL = '<w:rFonts w:ascii="Arial" w:cs="Arial" w:eastAsia="Arial" w:hAnsi="Arial"/>'
COUR = '<w:rFonts w:ascii="Courier New" w:cs="Courier New" w:eastAsia="Courier New" w:hAnsi="Courier New"/>'

def r(texto, b=False, i=False, sz=24, fonte=TNR, cor=None):
    p = fonte + ("<w:b/><w:bCs/>" if b else "") + ("<w:i/><w:iCs/>" if i else "")
    if cor: p += f'<w:color w:val="{cor}"/>'
    p += f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>'
    return f'<w:r><w:rPr>{p}</w:rPr><w:t xml:space="preserve">{escape(texto)}</w:t></w:r>'

def md(texto, sz=24, b=False, i=False, fonte=TNR):
    """**negrito**, *itálico*, `código` → runs."""
    out = []
    for tok in re.split(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)", texto):
        if not tok: continue
        if tok.startswith("**"): out.append(r(tok[2:-2], b=True, i=i, sz=sz, fonte=fonte))
        elif tok.startswith("`"): out.append(r(tok[1:-1], b=b, sz=sz - 3, fonte=COUR))
        elif tok.startswith("*"): out.append(r(tok[1:-1], b=b, i=True, sz=sz, fonte=fonte))
        else: out.append(r(tok, b=b, i=i, sz=sz, fonte=fonte))
    return "".join(out)

def p(conteudo, ppr):
    return f"<w:p><w:pPr>{ppr}</w:pPr>{conteudo}</w:p>"

CORPO = []
def par(t):   CORPO.append(p(md(t), '<w:spacing w:after="120" w:line="276"/><w:ind w:firstLine="720"/><w:jc w:val="both"/>'))
def h1(t):    CORPO.append(p(r(t, b=True, sz=26), '<w:pStyle w:val="SBCHeading1"/><w:spacing w:after="120" w:before="240"/>'))
def h2(t):    CORPO.append(p(r(t, b=True, sz=24), '<w:pStyle w:val="SBCHeading2"/><w:spacing w:after="100" w:before="200"/>'))
def leg_tab(t): CORPO.append(p(r(t, b=True, sz=20, fonte=ARIAL), '<w:keepNext/><w:spacing w:after="60" w:before="160"/><w:jc w:val="center"/>'))
def leg_fig(t): CORPO.append(p(r(t, b=True, sz=20, fonte=ARIAL), '<w:spacing w:after="160" w:before="60"/><w:jc w:val="center"/>'))
def ref(t):   CORPO.append(p(md(t), '<w:spacing w:after="100"/><w:ind w:left="283" w:hanging="283"/><w:jc w:val="left"/>'))

RELS, IMGS = [], 0
def figura(arquivo, largura_cm, legenda):
    global IMGS
    IMGS += 1
    rid = f"rIdImg{IMGS}"
    os.makedirs(f"{TMP}/word/media", exist_ok=True)
    nome = f"imagem{IMGS}.png"
    shutil.copy(arquivo, f"{TMP}/word/media/{nome}")
    RELS.append(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/{nome}"/>')
    w, h = Image.open(arquivo).size
    cx = int(largura_cm * 360000); cy = int(cx * h / w)
    draw = f'''<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{IMGS}" name="Figura {IMGS}"/><wp:cNvGraphicFramePr><a:graphicFrameLocks xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" noChangeAspect="1"/></wp:cNvGraphicFramePr><a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="{IMGS}" name="{nome}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>'''
    CORPO.append(p(draw, '<w:keepNext/><w:spacing w:before="120" w:after="0"/><w:jc w:val="center"/>'))
    leg_fig(legenda)

def tabela(cab, linhas, larguras_cm, sz=18, alinh=None):
    total = 8504
    soma = sum(larguras_cm)
    ws = [int(total * c / soma) for c in larguras_cm]
    ws[-1] = total - sum(ws[:-1])
    alinh = alinh or ["left"] * len(cab)
    mar = '<w:tcMar><w:top w:type="dxa" w:w="40"/><w:left w:type="dxa" w:w="80"/><w:bottom w:type="dxa" w:w="40"/><w:right w:type="dxa" w:w="80"/></w:tcMar>'
    def cel(t, w, a, cabec=False):
        sh = '<w:shd w:val="clear" w:color="auto" w:fill="E7E6E3"/>' if cabec else ""
        return (f'<w:tc><w:tcPr><w:tcW w:type="dxa" w:w="{w}"/>{sh}{mar}</w:tcPr>'
                f'<w:p><w:pPr><w:spacing w:after="0" w:line="240"/><w:jc w:val="{"center" if cabec else a}"/></w:pPr>{md(t, sz=sz, b=cabec)}</w:p></w:tc>')
    borda = "".join(f'<w:{b} w:val="single" w:color="auto" w:sz="4"/>' for b in ["top", "left", "bottom", "right", "insideH", "insideV"])
    x = (f'<w:tbl><w:tblPr><w:tblW w:type="dxa" w:w="{total}"/><w:jc w:val="center"/><w:tblBorders>{borda}</w:tblBorders>'
         f'<w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>' + "".join(f'<w:gridCol w:w="{w}"/>' for w in ws) + "</w:tblGrid>")
    x += '<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>' + "".join(cel(c, w, "center", True) for c, w in zip(cab, ws)) + "</w:tr>"
    for ln in linhas:
        x += '<w:tr><w:trPr><w:cantSplit/></w:trPr>' + "".join(cel(c, w, a) for c, w, a in zip(ln, ws, alinh)) + "</w:tr>"
    x += "</w:tbl>"
    CORPO.append(x)
    CORPO.append(p("", '<w:spacing w:after="60"/>'))

