import sys,os
from pathlib import Path
from editor import Window,QApplication,HOME,pdf
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
app=QApplication([]); app.setStyle('Fusion')
w=Window(); w.resize(1260,830); w.show();app.processEvents();w.load(HOME/'Try Folio.pdf');app.processEvents()
tmp=Path(os.environ['LOCALAPPDATA'])/'hermes/cache/scratch'; tmp.mkdir(parents=True,exist_ok=True);print(tmp.resolve())
w.scope.setCurrentIndex(1);app.processEvents();print([(r.text[:22],len(r.rows)) for r in w.items])
r=next(i for i in w.items if 'Make this' in i.text);w.select(r);app.processEvents();w.grab().save(str(tmp/'FolioBefore.png'))
w.editor.setPlainText('The new reading room');w.preview();app.processEvents();assert w.candidate;w.apply();w.go(1);w.recognize();print([i.text for i in w.items]);r=next(i for i in w.items if 'Tuesday' in i.text);w.select(r);w.editor.setPlainText('Our next meeting is on Friday.');w.preview();app.processEvents();print(w.note.text());w.grab().save(str(tmp/'FolioAfter.png'));assert w.candidate;w.apply();w.export(tmp/'FolioQA.pdf');w.close()
with pdf.open(tmp/'FolioQA.pdf') as d:
    for i,p in enumerate(d):
        print(p.get_text());p.get_pixmap().save(str(tmp/('FolioPage%d.png'%i)))
    assert 'Friday' in d[1].get_text() and 'Tuesday' not in d[1].get_text() and 'new reading room' in d[0].get_text()
