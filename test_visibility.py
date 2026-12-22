"""Contrast and interaction tests for the real Qt widgets, under both palettes."""
import os
from pathlib import Path
import pytest
from PySide6.QtGui import QPalette, QColor
from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QApplication, QScrollArea, QComboBox, QLineEdit
from PySide6.QtTest import QTest
from editor import Window, HOME


def luminance(rgb):
    def linear(n):return n/12.92 if n<=0.04045 else ((n+.055)/1.055)**2.4
    return sum(a*linear(c) for a,c in zip((.2126,.7152,.0722),rgb.getRgbF()[:3]))


def readable(palette,fg,bg):
    ink,paper=palette.color(fg),palette.color(bg)
    a,b=sorted([luminance(ink),luminance(paper)])
    score=(b+.05)/(a+.05)
    print(f'{fg.name}: {ink.name()} on {paper.name()} = {score:.1f}:1')
    assert score>=4.5, (fg.name,ink.name(),paper.name(),score)


@pytest.fixture(params=['dark','light'])
def ui(request):
    app=QApplication.instance() or QApplication([]);app.setStyle('Fusion')
    original=app.palette();palette=QPalette(original)
    dark=request.param=='dark'
    for role in (QPalette.Window,QPalette.Base,QPalette.Button):palette.setColor(role,QColor('#1e1e1e' if dark else '#ffffff'))
    for role in (QPalette.WindowText,QPalette.Text,QPalette.ButtonText):palette.setColor(role,QColor('white' if dark else 'black'))
    app.setPalette(palette)
    w=Window();w.resize(1200,825);w.show();app.processEvents();w.load(HOME/'Try Folio.pdf');w.select(w.items[2]);app.processEvents()
    yield w,request.param
    for c in w.findChildren(QComboBox):c.hidePopup()
    w.pending=w.dirty=False;w.close();w.deleteLater();app.processEvents();app.setPalette(original)


def capture(widget,name):
    folder=os.getenv('FOLIO_CHECKS')
    if folder: assert widget.grab().save(str(Path(folder)/('Folio-'+name+'.png')))


def test_dropdowns(ui):
    w,theme=ui
    for field in (w.font,w.lang,w.scope,w.mode,w.align):
        field.showPopup();view=field.view()
        QTest.qWaitForWindowExposed(view.window(),1500);QTest.qWait(80)
        assert view.isVisible();capture(view.window(),theme+'-'+field.itemText(0).split()[0])
        for target in (view,view.viewport()):
            readable(target.palette(),QPalette.Text,QPalette.Base)
            readable(target.palette(),QPalette.HighlightedText,QPalette.Highlight)
        assert view.window().height()<500
        if field is w.font:
            bar=view.verticalScrollBar();assert bar.isVisible() and bar.maximum()>0
            assert view.window().rect().contains(bar.mapTo(view.window(),bar.rect().center()))
            index=field.model().index(field.findText('Arial'),0);assert index.isValid()
            view.scrollTo(index);QApplication.processEvents();rect=view.visualRect(index)
            QTest.mouseClick(view.viewport(),Qt.LeftButton,pos=rect.center());assert field.currentText()=='Arial'
            w.preview();assert w.candidate;w.reset();w.select(w.items[2])
        else:field.hidePopup()


def test_fields_and_small_window(ui):
    w,theme=ui
    capture(w,theme+'-editing')
    for field in [w.editor,w.find,w.page,w.pt,w.width,w.mode,w.font,w.lang,w.scope,w.align]:
        readable(field.palette(),QPalette.Text,QPalette.Base)
        readable(field.palette(),QPalette.HighlightedText,QPalette.Highlight)
    readable(w.find.palette(),QPalette.PlaceholderText,QPalette.Base)
    readable(w.commit.palette(),QPalette.ButtonText,QPalette.Button)
    for field in (w.font,w.lang,w.scope,w.mode,w.align,w.page,w.pt,w.width):
        image=field.grab().toImage();middle=image.height()//2
        bands=[(middle-4,middle+5)] if isinstance(field,QComboBox) else [(4,middle-2),(middle+2,image.height()-4)]
        for y0,y1 in bands:
            assert sum(luminance(image.pixelColor(x,y))<.25 for x in range(image.width()-16,image.width()-4) for y in range(y0,y1))>6, 'missing arrow'
    w.resize(1030,640);QTest.qWait(50)
    side=next(a for a in w.findChildren(QScrollArea) if a is not w.scroll)
    assert not side.horizontalScrollBar().maximum()
    for target in (w.lang,w.editor,w.font,w.pt,w.align,w.commit):
        side.ensureWidgetVisible(target);QApplication.processEvents()
        assert side.viewport().rect().contains(target.mapTo(side.viewport(),target.rect().center()))
    capture(w,theme+'-compact')
