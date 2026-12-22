from pathlib import Path
import pymupdf as pdf
import pytest


def sample(font='tibi', path=None):
    doc=pdf.open(); p=doc.new_page(width=450,height=320)
    p.draw_rect((20,20,420,290),color=(0,0,1),fill=(.95,.97,1))
    p.insert_text((44,68),'Invoice sample',fontsize=19,fontname=font,fontfile=path,color=(.2,.3,.5))
    p.insert_text((44,96),'Do not touch',fontsize=12)
    doc.new_page().insert_text((50,55),'Page two')
    return doc.tobytes()


def test_native():
    from engine import regions, edited
    data=sample(); doc=pdf.open(stream=data); r=regions(doc[0])[0]
    output,info=edited(data,0,r,'Payment date')
    with pdf.open(stream=output) as out:
        assert 'Invoice' not in out[0].get_text() and 'Payment date' in out[0].get_text()
        assert 'Do not touch' in out[0].get_text() and 'Page two' in out[1].get_text()
        s=next(s for b in out[0].get_text('dict')['blocks'] for l in b['lines'] for s in l['spans'] if 'Payment' in s['text'])
        assert (s['font'],s['size'],s['origin'],s['color'])==('Times-BoldItalic',19,(44,68),r.color)
        assert out[0].get_pixmap().pixel(33,33)==doc[0].get_pixmap().pixel(33,33)
    assert 'Invoice' in doc[0].get_text()
def test_embedded_and_substitution():
    import engine as e
    data=sample('MyFont','C:/Windows/Fonts/arialbd.ttf'); doc=pdf.open(stream=data)
    r=e.regions(doc[0])[0]; output,info=e.edited(data,0,r,'Approved')
    assert 'Embedded' in info
    result=pdf.open(stream=output); rr=next(x for x in e.regions(result[0]) if 'Approved' in x.text)
    assert rr.font==r.font and rr.size==r.size
    r.font='UnknownCalibriAlternative'
    output,info=e.edited(data,0,r,'Different')
    assert 'Substitute' in info and 'Different' in pdf.open(stream=output)[0].get_text()
    output,info=e.edited(data,0,r,'Manual',choice='Courier-Bold')
    assert any(x.font=='Courier-Bold' and x.text=='Manual' for x in e.regions(pdf.open(stream=output)[0]))


def test_bengali():
    import engine as e
    data=sample(); r=e.regions(pdf.open(stream=data)[0])[0]
    out,info=e.edited(data,0,r,'বাংলা লেখা')
    assert 'Bengali' in info
    assert 'বাংলা লেখা' in pdf.open(stream=out)[0].get_text()
def test_paragraph_wrap_and_fit():
    import engine as e
    d=pdf.open(); p=d.new_page(width=360,height=260)
    p.insert_text((35,50),'Old paragraph line one\nand second line',fontsize=12,lineheight=1.22)
    p.insert_text((35,165),'Footer',fontsize=12)
    r=e.regions(p,paragraph=True)[0]; assert len(r.rows)==2
    out,info=e.edited(d.tobytes(),0,r,'The words should flow into several lines of text.',width=112)
    page=pdf.open(stream=out)[0]; assert 'Old' not in page.get_text() and 'second' not in page.get_text()
    assert 'Footer' in page.get_text() and len(e.regions(page))>=4
    with pytest.raises(ValueError,match='overlap|page'):
        e.edited(d.tobytes(),0,r,'longer text '*15,width=100)
    out,info=e.edited(d.tobytes(),0,r,'Fit this text',width=47,mode='Fit')
    assert next(x for x in e.regions(pdf.open(stream=out)[0]) if 'Fit' in x.text).size<12


def test_new_and_delete():
    import engine as e
    d=sample(); r=e.regions(pdf.open(stream=d)[0])[0]; out,_=e.edited(d,0,r,'')
    assert 'Invoice' not in pdf.open(stream=out)[0].get_text()
    new=e.Region('',pdf.Rect(45,180,305,205),(45,200),kind='New')
    out,_=e.edited(out,0,new,'Added note',size=14,color=0x007766,align='Right',width=260)
    line=next(x for x in e.regions(pdf.open(stream=out)[0]) if 'Added' in x.text)
    assert abs(line.box.x1-305)<1 and line.color==0x007766
def scan():
    document=pdf.open(); p=document.new_page(width=480,height=240)
    p.insert_text((42,70),'Invoice sample 12345',fontsize=24,fontname='hebo')
    p.insert_text((42,145),'Keep this line',fontsize=18)
    scan=pdf.open(); p2=scan.new_page(width=480,height=240)
    p2.insert_image(p.rect,pixmap=p.get_pixmap(matrix=pdf.Matrix(3,3)))
    return scan.tobytes(deflate=True)


def test_ocr():
    import engine as e
    data=scan(); doc=pdf.open(stream=data); rows=e.ocr(doc[0],'eng+ben')
    assert len(rows)==2 and 'Invoice' in rows[0].text
    r=e.match_scan(doc[0],rows[0]); assert 'Bold' in r.font and abs(r.size-24)<3
    out,info=e.edited(data,0,r,'Paid today',others=rows)
    p=pdf.open(stream=out)[0]; assert 'Paid today' in p.get_text()
    assert 'Invoice' not in ' '.join(z.text for z in e.ocr(p))
    assert p.get_pixmap().pixel(240,61)==(255,255,255)
    out=e.searchable(out,{0:rows[1:]})
    assert 'Keep this line' in pdf.open(stream=out)[0].get_text()
    assert pdf.open(stream=out)[0].get_pixmap().samples==p.get_pixmap().samples
def test_subset_glyphs():
    import engine as e
    doc=pdf.open(stream=sample('custom','C:/Windows/Fonts/arial.ttf')); doc.subset_fonts()
    data=doc.tobytes(garbage=4); p=pdf.open(stream=data)[0]; r=e.regions(p)[0]
    out,info=e.edited(data,0,r,'voice')
    assert 'Embedded' in info and 'voice' in pdf.open(stream=out)[0].get_text()
    out,info=e.edited(data,0,r,'Zone')
    assert 'Installed' in info and 'Zone' in pdf.open(stream=out)[0].get_text()
def test_reedit_shaped():
    import engine as e
    data=sample(); r=e.regions(pdf.open(stream=data)[0])[0]
    out,_=e.edited(data,0,r,'বাংলা লেখা')
    line=next(z for z in e.regions(pdf.open(stream=out)[0]) if 'বাংলা' in z.text)
    assert line.box.width>80
    last,_=e.edited(out,0,line,'New',choice='Helvetica')
    page=pdf.open(stream=last)[0]
    assert 'বাংলা' not in page.get_text() and 'New' in page.get_text()
    assert not [s for s in page.get_texttrace() if 'Bengali' in s['font'] and s['chars']]
def test_window(tmp_path):
    from editor import QApplication, Window, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtCore import QPoint
    app=QApplication.instance() or QApplication([])
    source=tmp_path/'original.pdf'; original=sample(); source.write_bytes(original)
    window=Window(); window.show(); app.processEvents(); window.load(source); app.processEvents()
    assert window.doc.page_count==2
    QTest.mouseClick(window.canvas,Qt.LeftButton,pos=QPoint(int(65*window.zoom),int(62*window.zoom)))
    assert window.editor.toPlainText()=='Invoice sample'
    window.editor.setPlainText('Updated title'); window.preview(); assert window.candidate
    window.apply(); assert 'Updated title' in window.doc[0].get_text()
    window.undo(); assert 'Invoice' in window.doc[0].get_text()
    window.redo(); assert 'Updated title' in window.doc[0].get_text()
    window.go(1); assert window.index==1
    with pytest.raises(ValueError): window.export(source)
    dest=tmp_path/'result.pdf'; window.export(dest)
    assert 'Updated title' in pdf.open(dest)[0].get_text() and source.read_bytes()==original
    other=tmp_path/'scan.pdf';other.write_bytes(scan());window.load(other);window.recognize()
    assert len(window.scans[0])==2
    window.select(window.scans[0][0]);window.editor.setPlainText('Paid');window.apply()
    window.export(dest);text=pdf.open(dest)[0].get_text(); assert 'Paid' in text and 'Keep this line' in text
    assert 'Invoice' not in text;window.close()


@pytest.mark.parametrize('chosen,approve', [('report.txt',False), ('report.txt',True), ('report.txt.pdf',None)])
def test_save_as_overwrite_confirmation(tmp_path,monkeypatch,chosen,approve):
    from editor import QApplication, QFileDialog, QMessageBox, Window
    app=QApplication.instance() or QApplication([])
    source=tmp_path/'original.pdf'; original=sample(); source.write_bytes(original)
    dest=tmp_path/'report.txt.pdf'; existing=sample('cour'); dest.write_bytes(existing)
    prompts=[]

    def confirm(parent,title,message,*args):
        prompts.append(message)
        return QMessageBox.Yes if approve else QMessageBox.No

    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args: (str(tmp_path/chosen),''))
    monkeypatch.setattr(QMessageBox,'question',confirm)
    window=Window(); window.load(source)
    try:
        window.save_as()
        assert dest.read_bytes()==(existing if approve is False else original)
        if approve is None:  # The file dialog already confirmed the explicit PDF path.
            assert not prompts
        else:
            assert len(prompts)==1 and str(dest) in prompts[0]
    finally:
        window.close()


def test_distribution():
    here=Path(__file__).resolve().parent
    assert (here/'PDF Editor.exe').is_file() and (here/'folio.ico').is_file()
    import engine as e
    with pdf.open(here/'Try Folio.pdf') as d:
        assert d.page_count==2 and e.regions(d[0])
        assert not e.regions(d[1]) and len(e.ocr(d[1]))>1
def test_bangla_ocr_and_index():
    import engine as e
    d=pdf.open();p=d.new_page(width=500,height=200)
    s='আমার সোনার বাংলা 2026'
    e.draw(p,e.face_of('Noto Sans Bengali','Selected',e.BENGALI.read_bytes()),(35,80),s,26,0)
    scan=pdf.open();q=scan.new_page(width=500,height=200)
    q.insert_image(q.rect,pixmap=p.get_pixmap(matrix=pdf.Matrix(4,4)))
    rows=e.ocr(q,'ben+eng');assert rows[0].text==s
    rows[0].text='বাংলা English 2026'
    output=e.searchable(scan.tobytes(),{0:rows});assert rows[0].text in pdf.open(stream=output)[0].get_text()
def test_search_spaces():
    import engine as e
    data=sample(); r=e.regions(pdf.open(stream=data)[0])[0]
    out,_=e.edited(data,0,r,'Updated title',choice='Arial')
    assert 'Updated title' in pdf.open(stream=out)[0].get_text()
def test_scanned_paragraph(tmp_path):
    from editor import QApplication, Window
    app=QApplication.instance() or QApplication([])
    d=pdf.open();p=d.new_page(width=480,height=300)
    p.insert_text((40,60),'Welcome to the reading room.\nPlease leave the tables clean.\nReturn all library books on time.',fontsize=16,lineheight=1.27)
    file=tmp_path/'example.png';p.get_pixmap(matrix=pdf.Matrix(3,3)).save(file)
    w=Window();w.load(file);w.lang.setCurrentIndex(0);w.recognize();w.scope.setCurrentIndex(1)
    assert len(w.items)==1 and len(w.items[0].rows)==3
    w.select(w.items[0]);assert abs(w.pt.value()-26.4)<2
    w.editor.setPlainText('Welcome to the new reading room. Please return books on time.');w.apply()
    assert not w.scans[0] and 'Welcome' in w.doc[0].get_text()
    assert len(w.items[0].rows)>1
    w.undo();assert len(w.scans[0])==3;w.dirty=False;w.close()
