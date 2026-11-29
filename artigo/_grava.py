# ================================================================== grava
doc = open(f"{TMP}/word/document.xml", encoding="utf-8").read()
ini = doc.index("<w:body>") + len("<w:body>")
fim = doc.index("<w:sectPr>")
doc = doc[:ini] + "".join(CAB + CORPO) + doc[fim:]
open(f"{TMP}/word/document.xml", "w", encoding="utf-8").write(doc)
rels = open(f"{TMP}/word/_rels/document.xml.rels", encoding="utf-8").read()
rels = rels.replace("</Relationships>", "".join(RELS) + "</Relationships>")
open(f"{TMP}/word/_rels/document.xml.rels", "w", encoding="utf-8").write(rels)
# título nas propriedades do documento
core = f"{TMP}/docProps/core.xml"
c = open(core, encoding="utf-8").read()
c = re.sub(r"<dc:title>.*?</dc:title>", "<dc:title>Frota sob Controle: MySQL, Sistema Web e Robô de Testes</dc:title>", c)
open(core, "w", encoding="utf-8").write(c)
if os.path.exists(SAIDA): os.remove(SAIDA)
z = zipfile.ZipFile(SAIDA, "w", zipfile.ZIP_DEFLATED)
for raiz, _, arqs in os.walk(TMP):
    for a in arqs:
        cam = os.path.join(raiz, a)
        z.write(cam, os.path.relpath(cam, TMP))
z.close()
print("ok:", SAIDA, "figuras:", IMGS)
