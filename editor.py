"""Folio — local PDF text editor for Windows."""
import os, sys, tempfile, traceback, logging
from pathlib import Path
from PIL import Image, ImageOps
from PySide6.QtCore import Qt, QTimer, QRectF, QPoint, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QImage, QPixmap, QShortcut, QKeySequence, QIcon, QPalette
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QScrollArea,QVBoxLayout,QHBoxLayout,
    QPushButton,QLabel,QLineEdit,QPlainTextEdit,QComboBox,QCheckBox,QDoubleSpinBox,QSpinBox,
    QFileDialog,QMessageBox,QColorDialog,QStackedWidget,QProgressDialog,QFrame,QListView)
import engine as e
from engine import pdf, HOME

def apply_palette():
    # The document tools are light. Qt popups and dialogs are separate windows
    # and must not pick up a dark Base behind our dark foreground on Windows.
    app=QApplication.instance()
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    p=QPalette(app.palette())
    colors={'Window':'#f5f8fb','WindowText':'#1a3045','Base':'#ffffff',
            'AlternateBase':'#f2f6fa','Text':'#1a3045','PlaceholderText':'#526579',
            'Button':'#eef3f7','ButtonText':'#1a3045','Highlight':'#086b60',
            'HighlightedText':'#ffffff','Accent':'#086b60','ToolTipBase':'#ffffff',
            'ToolTipText':'#1a3045','Light':'#ffffff','Midlight':'#e3ebf2',
            'Mid':'#9daebe','Dark':'#546a7c','Shadow':'#33465a','Link':'#075f99'}
    for role,value in colors.items():p.setColor(getattr(QPalette.ColorRole,role),QColor(value))
    for role in (QPalette.ButtonText,QPalette.Text,QPalette.WindowText):
        p.setColor(QPalette.Disabled,role,QColor('#536577'))
    app.setPalette(p)


STYLE='''
QWidget {font-family:'Segoe UI'; font-size:13px; color:#1a3045;}
QMainWindow, #panel,#bar {background:#ffffff;}
#header {background:#12283b;} #header QLabel {color:#eaf6fc;} #header #brand {font-size:21px; font-weight:700;}
#header QPushButton {background:#254359; border:1px solid #406078; color:white;}
#header QPushButton:hover {background:#32546b;}
#header QPushButton:disabled {color:#c1cfde;background:#223b50;}
#header #primary,#primary {background:#08796c;color:white;border:1px solid #08796c;font-weight:600;}
#header #primary:hover,#primary:hover {background:#006258;}
#header #primary:disabled,#primary:disabled {background:#d8e3ea;border-color:#b7c7cd;color:#415364;}
QPushButton,QLineEdit,QPlainTextEdit,QDoubleSpinBox,QSpinBox,QComboBox {border:1px solid #c9d5df;background:#fff;padding:6px;border-radius:5px;}
QPushButton {padding:7px 11px;font-weight:500;} QPushButton:hover {background:#eff6fb;border-color:#8faaba;}
QPushButton:checked {background:#d8f3ec;color:#095f55;border-color:#52ac99;}
QPushButton:disabled,QLineEdit:disabled,QPlainTextEdit:disabled,QComboBox:disabled,QDoubleSpinBox:disabled {color:#536577;background:#f2f5f7;}
QPlainTextEdit:focus,QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus,QPushButton:focus {border:1px solid #08796c;}
QPlainTextEdit,QLineEdit,QComboBox,QDoubleSpinBox,QSpinBox {selection-color:white;selection-background-color:#086b60;placeholder-text-color:#526579;}
QPlainTextEdit {font-size:16px;padding:8px;}
QComboBox {combobox-popup:0;}
QComboBox::drop-down {width:20px;border:0;}
QComboBox::down-arrow,QSpinBox::down-arrow,QDoubleSpinBox::down-arrow {image:url("@UI@/down.svg");width:11px;height:8px;}
QSpinBox::up-arrow,QDoubleSpinBox::up-arrow {image:url("@UI@/up.svg");width:11px;height:8px;}
QSpinBox::up-button,QDoubleSpinBox::up-button,QSpinBox::down-button,QDoubleSpinBox::down-button {width:18px;border:0;background:#eef4f8;}
QSpinBox::up-button:hover,QDoubleSpinBox::up-button:hover,QSpinBox::down-button:hover,QDoubleSpinBox::down-button:hover {background:#cceae6;}
QComboBox QAbstractItemView {background:#fff;color:#1a3045;selection-color:#fff;selection-background-color:#086b60;outline:0;border:1px solid #899eae;}
QComboBox QAbstractItemView::item {padding:5px 8px;min-height:19px;}
QComboBox QAbstractItemView::item:hover {color:#113c37;background:#d7f3eb;}
QComboBox QAbstractItemView::item:selected {color:white;background:#086b60;}
QMenu {background:white;color:#1a3045;border:1px solid #899eae;}
QMenu::item:selected {background:#086b60;color:#fff;}
QMenu::item:disabled {color:#536577;}
QScrollBar:vertical {width:14px;background:#e7eef4;margin:0;}
QScrollBar:horizontal {height:14px;background:#e7eef4;margin:0;}
QScrollBar::handle {background:#647d91;min-height:30px;min-width:30px;border-radius:5px;margin:2px;}
QScrollBar::handle:hover {background:#08796c;}
QScrollBar::add-line,QScrollBar::sub-line {height:0;width:0;}
QScrollBar::add-page,QScrollBar::sub-page {background:transparent;}
QScrollArea {border:0;} #stage, #welcome {background:#dfe7ee;}
#section {font-size:16px;font-weight:600;} #small {color:#536a7d;font-size:12px;font-weight:600;}
#muted {color:#506679;} #hero {font-size:29px;font-weight:600;} #danger {color:#b3303d;}
#status {background:#f4f7f9;border-top:1px solid #d6e0e6;color:#3c5367;padding:6px 16px;}
QCheckBox {spacing:6px;} QToolTip {background:white;color:#123;padding:6px;}
'''.replace('@UI@',(HOME/'ui').as_posix())

def label(text,name='',wrap=False):
    w=QLabel(text); w.setTextFormat(Qt.PlainText); w.setObjectName(name); w.setWordWrap(wrap); return w


def button(text,fn,name='',tip=''):
    w=QPushButton(text); w.setObjectName(name); w.setCursor(Qt.PointingHandCursor)
    w.clicked.connect(lambda checked=False:fn()); w.setToolTip(tip); return w


def combo(items):
    w=QComboBox(); view=QListView();view.setUniformItemSizes(True)
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    w.setView(view);w.setMaxVisibleItems(11);w.addItems(items)
    view.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    return w


def spin():
    w=QDoubleSpinBox(); w.setDecimals(2); w.setRange(1,5000); w.setSuffix(' pt'); w.setKeyboardTracking(False);return w


def row(parent,*widgets):
    layout=QHBoxLayout();layout.setSpacing(7);parent.addLayout(layout)
    for w in widgets:
        if w is None:layout.addStretch()
        elif isinstance(w,tuple): layout.addWidget(*w)
        else: layout.addWidget(w)
    return layout


def block(name,margins=(16,10,16,10)):
    w=QWidget(); w.setObjectName(name); layout=QVBoxLayout(w);layout.setContentsMargins(*margins);layout.setSpacing(9);return w,layout


class Canvas(QLabel):
    def __init__(self,window):
        super().__init__();self.win=window;self.setMouseTracking(True);self.hover=None

    def point(self,pos):
        w=self.win
        return pdf.Point(pos.x()/w.zoom,pos.y()/w.zoom)*w.doc[w.index].derotation_matrix

    def hit(self,pos):
        pt=self.point(pos)
        return min((r for r in self.win.items if pt in r.box+(-1,-1,1,1)),key=lambda r:r.box.get_area(),default=None)

    def mouseMoveEvent(self,ev):
        self.hover=self.hit(ev.position());self.setCursor(Qt.CrossCursor if self.win.add.isChecked() else Qt.IBeamCursor if self.hover else Qt.ArrowCursor);self.update()

    def leaveEvent(self,ev): self.hover=None;self.update()

    def mousePressEvent(self,ev):
        if ev.button()!=Qt.LeftButton:return
        w=self.win
        if w.add.isChecked():
            pt=self.point(ev.position());w.add.setChecked(False)
            box=pdf.Rect(pt.x,pt.y-10,min(pt.x+225,w.doc[w.index].cropbox.width),pt.y+3)
            w.select(e.Region('',box,(pt.x,pt.y),kind='New'))
        else:
            hit=self.hit(ev.position())
            if hit:w.select(hit)
            elif not w.items:w.status.setText('No editable text here. Choose OCR page to recognize a scan, or use Add text.')

    def paintEvent(self,ev):
        super().paintEvent(ev);w=self.win
        if not w.doc or w.candidate:return
        mat=w.doc[w.index].rotation_matrix*pdf.Matrix(w.zoom,w.zoom)
        painter=QPainter(self)
        for r in w.items:
            active=r is w.selected or r is self.hover
            if not active and not w.outlines.isChecked():continue
            color=QColor('#087b66' if r.kind!='OCR' else '#a35a07');color.setAlpha(220 if active else 88)
            painter.setPen(QPen(color,2 if active else 1));color.setAlpha(35 if active else 5);painter.setBrush(color)
            rect=r.box*mat;painter.drawRect(QRectF(rect.x0,rect.y0,rect.width,rect.height))
        painter.end()


class Window(QMainWindow):
    def __init__(self):
        apply_palette()
        super().__init__(); self.setWindowTitle('Folio  ·  PDF Editor'); self.setWindowIcon(QIcon(str(HOME/'folio.ico')))
        self.setAcceptDrops(True);self.setStyleSheet(STYLE);self.resize(1320,865);self.setMinimumSize(1030,640)
        self.doc=self.selected=self.current=self.candidate=None;self.zoom=1.25;self.index=0;self.items=[];self.scans={}
        self.back=[];self.forward=[];self.dirty=False;self.pending=False;self.changing=False;self.loaded_fonts=False
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.preview)
        shell,main=block('main',(0,0,0,0));main.setSpacing(0);self.setCentralWidget(shell)
        head,h=block('header');main.addWidget(head)
        self.title=label('PDF Text Editor');self.ub=button('Undo',self.undo,tip='Ctrl+Z');self.rb=button('Redo',self.redo,tip='Ctrl+Y')
        self.save=button('Save a copy',self.save_as,'primary','Ctrl+Shift+S')
        row(h,label('Folio','brand'),label('   /   '),(self.title,1),button('Open…',self.open_dialog,tip='Ctrl+O'),self.ub,self.rb,self.save,button('Help',self.help))
        self.bar,b=block('bar',(14,8,14,8));main.addWidget(self.bar)
        self.page=QSpinBox();self.page.setRange(1,1);self.page.setKeyboardTracking(False); self.page.setFixedWidth(72); self.page.valueChanged.connect(lambda n:self.go(n-1))
        self.total=label('/ 1');self.zoomtext=label('125%');self.zoomtext.setFixedWidth(44);self.zoomtext.setAlignment(Qt.AlignCenter)
        self.add=button('+ Add text',lambda:self.status.setText('Click on the page where the new baseline should begin.'));self.add.setCheckable(True)
        self.outlines=QCheckBox('Text boxes');self.outlines.setChecked(True);self.outlines.toggled.connect(lambda:self.canvas.update())
        self.find=QLineEdit();self.find.setPlaceholderText('Find text…');self.find.setMaximumWidth(202);self.find.returnPressed.connect(self.search)
        row(b,button('‹',lambda:self.go(self.index-1)),self.page,self.total,button('›',lambda:self.go(self.index+1)),None,
            button('−',lambda:self.scale(self.zoom/1.2)),self.zoomtext,button('+',lambda:self.scale(self.zoom*1.2)),button('Fit width',self.fit),None,
            self.outlines,self.add,self.find,button('Next',self.search))
        self.stack=QStackedWidget();main.addWidget(self.stack,1)
        welcome,wel=block('welcome');self.stack.addWidget(welcome);wel.addStretch()
        row(wel,None,label('Edit text in a PDF','hero'),None);row(wel,None,label('Drop a PDF or scan here, or choose a file from this computer.','muted'),None)
        wel.addSpacing(12);row(wel,None,button('Open PDF or image…',self.open_dialog,'primary'),button('Try a sample',lambda:self.try_load(HOME/'Try Folio.pdf')),None)
        wel.addSpacing(20);row(wel,None,label('Local processing    /    English & Bangla OCR    /    Save as a separate PDF','small'),None);wel.addStretch()
        desk=QWidget();self.stack.addWidget(desk);body=QHBoxLayout(desk);body.setContentsMargins(0,0,0,0);body.setSpacing(0)
        self.scroll=QScrollArea();self.scroll.viewport().setObjectName('stage');self.scroll.setAlignment(Qt.AlignHCenter|Qt.AlignTop);body.addWidget(self.scroll,1)
        self.canvas=Canvas(self); self.scroll.setWidget(self.canvas)
        side=QScrollArea();side.setFixedWidth(384);side.setWidgetResizable(True);body.addWidget(side)
        panel,form=block('panel',(18,16,18,18));side.setWidget(panel)
        self.lang=combo(['English','Bangla','English + Bangla']);self.lang.setCurrentIndex(2)
        row(form,label('Scan recognition','section'),None,self.lang)
        row(form,(button('OCR page',self.recognize),1),(button('OCR all pages',lambda:self.recognize(True)),1))
        self.layer=QCheckBox('Include searchable OCR text in copy'); self.layer.setChecked(True);form.addWidget(self.layer)
        line=QFrame();line.setFrameShape(QFrame.HLine);line.setStyleSheet('color:#dbe3e9');form.addWidget(line)
        self.scope=combo(['Text run','Paragraph']);self.scope.currentIndexChanged.connect(self.regroup)
        row(form,label('Edit text','section'),None,self.scope)
        self.details=label('Click a text box on the page.','muted',True);form.addWidget(self.details)
        self.editor=QPlainTextEdit();self.editor.setMinimumHeight(96);self.editor.setMaximumHeight(195);self.editor.setPlaceholderText('Replacement text…');form.addWidget(self.editor,1)
        self.font=combo(['Automatic — match original']+e.BASE);self.font.setMinimumWidth(100);self.font.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.font.view().setMinimumWidth(345)
        self.font.currentTextChanged.connect(self.font.setToolTip)
        self.font.setToolTip(self.font.currentText())
        self.browse=button('Load…',self.load_font,tip='Choose a TTF or OTF file');form.addWidget(label('TYPEFACE','small'));row(form,(self.font,1),self.browse)
        self.pt=spin();self.pt.setRange(1,700);self.width=spin();self.colorbtn=button('Color',self.pick_color);self.colorbtn.setFixedWidth(83)
        row(form,(label('SIZE','small'),1),(label('WIDTH','small'),1),label('INK             ','small'))
        row(form,(self.pt,1),(self.width,1),self.colorbtn)
        self.mode=combo(['Wrap','Fit']);self.align=combo(['Left','Center','Right']);row(form,(self.mode,1),(self.align,1))
        self.mode.setToolTip('Wrap at the selected width, or shrink to fit each typed line.')
        self.note=label('Changes preview on the page before you apply them.','muted',True);self.note.setMinimumHeight(48);form.addWidget(self.note)
        self.remove=button('Delete',self.delete,'danger');self.cancel=button('Cancel',self.reset);self.commit=button('Apply edit',self.apply,'primary','Ctrl+Enter')
        row(form,self.remove,self.cancel,(self.commit,1))
        self.controls=[self.editor,self.font,self.browse,self.pt,self.width,self.mode,self.align,self.colorbtn,self.remove,self.cancel,self.commit]
        self.status=label('Ready   •   Files stay on this computer.','status');main.addWidget(self.status)
        for signal in (self.editor.textChanged,self.font.currentIndexChanged,self.pt.valueChanged,self.width.valueChanged,self.mode.currentIndexChanged,self.align.currentIndexChanged):signal.connect(self.changed)
        for key,fn in [('Ctrl+O',self.open_dialog),('Ctrl+S',self.save_as),('Ctrl+Shift+S',self.save_as),('Ctrl+Return',self.apply),('Escape',self.reset),('Ctrl+Z',self.undo),('Ctrl+Y',self.redo),('Ctrl+F',self.find.setFocus),('Ctrl+=',lambda:self.scale(self.zoom*1.2)),('Ctrl+-',lambda:self.scale(self.zoom/1.2))]:
            QShortcut(QKeySequence(key),self,activated=fn)
        self.bar.hide();self.reset();self.refresh_buttons()

    def refresh_buttons(self):
        self.save.setEnabled(bool(self.doc));self.ub.setEnabled(bool(self.back));self.rb.setEnabled(bool(self.forward))
        self.setWindowTitle(('• ' if self.dirty or self.pending else '')+(self.path.name+'  —  ' if self.doc else '')+'Folio PDF Editor')

    def error(self,msg):QMessageBox.warning(self,'Folio',str(msg))

    def help(self):
        QMessageBox.information(self,'Using Folio','Open a PDF, PNG, JPG, BMP or TIFF. Click a green text box and edit on the right. Paragraph groups nearby lines of one style. Choose Wrap or Fit, then Apply edit (Ctrl+Enter). Escape cancels.\n\nFor scans, choose the language and run OCR. Click amber boxes to proofread. OCR estimates the font and fills the original line with a sampled paper color. Check photos, stamps and textured backgrounds closely.\n\nAutomatic uses available PDF glyphs or a matching system font before substituting. Load a licensed TTF/OTF for a closer match. Changes are local to the selected box; later content does not move.\n\nSave a copy (Ctrl+S) keeps the original intact. Editing can invalidate signatures. This is not a secure redaction tool.')

    def discard(self,whole=False):
        if not self.pending and not (whole and self.dirty):return True
        msg='Discard unsaved changes?' if whole else 'Discard the current preview without applying it?'
        return QMessageBox.question(self,'Folio',msg,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes

    def closeEvent(self,event):
        if self.discard(True):event.accept()
        else:event.ignore()

    def dragEnterEvent(self,event):
        if event.mimeData().hasUrls() and event.mimeData().urls()[0].isLocalFile():event.acceptProposedAction()

    def dropEvent(self,event):self.try_load(Path(event.mimeData().urls()[0].toLocalFile()))

    def open_dialog(self):
        name,_=QFileDialog.getOpenFileName(self,'Open PDF or image','','Documents (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp)')
        if name:self.try_load(Path(name))

    def try_load(self,path):
        if not self.discard(True):return
        try:self.load(path)
        except Exception as exc:self.error(exc)

    def load(self,path):
        path=Path(path).resolve()
        if path.suffix.lower()=='.pdf':data=path.read_bytes()
        else:
            import io
            from PIL import ImageSequence
            with Image.open(path) as im,pdf.open() as d:
                for frame in ImageSequence.Iterator(im):
                    pic=ImageOps.exif_transpose(frame).convert('RGB');buf=io.BytesIO();pic.save(buf,'PNG')
                    scale=792/max(pic.size);page=d.new_page(width=pic.width*scale,height=pic.height*scale);page.insert_image(page.rect,stream=buf.getvalue())
                data=d.tobytes(deflate=True)
        doc=pdf.open(stream=data,filetype='pdf')
        if doc.needs_pass or not doc.permissions & pdf.PDF_PERM_MODIFY or doc.metadata.get('encryption'):
            raise ValueError('Choose an unencrypted PDF that permits editing.')
        if not doc.page_count:raise ValueError('The file has no pages.')
        doc[0].get_pixmap(matrix=pdf.Matrix(.1,.1))
        self.reset(False);self.path=path;self.current=data;self.doc=doc;self.index=0;self.scans={};self.back=[];self.forward=[];self.dirty=False
        self.title.setText(path.name if len(path.name)<64 else path.name[:60]+'…');self.total.setText(f'/ {len(doc)}')
        self.stack.setCurrentIndex(1);self.bar.show();self.page.blockSignals(True);self.page.setMaximum(len(doc));self.page.blockSignals(False)
        self.zoom=min(1.5,850/doc[0].rect.width);self.refresh(True)

    def refresh(self,top=False):
        self.reset(False);p=self.doc[self.index];self.page.blockSignals(True);self.page.setValue(self.index+1);self.page.blockSignals(False)
        native=e.regions(p,self.scope.currentIndex()==1);scanned=self.scans.get(self.index,[])
        self.items=native+(e.group_rows(scanned) if self.scope.currentIndex() else scanned)
        self.render();self.refresh_buttons()
        if top:self.scroll.verticalScrollBar().setValue(0)
        self.status.setText(f'Page {self.index+1} of {len(self.doc)}    •    {len(native)} text boxes    •    {len(scanned)} OCR lines    |    '+('Click a box to edit.' if self.items else 'Image or outline text? Try OCR page.'))
        if not self.items:self.details.setText('No visible text detected. Choose OCR page above for a scan.')

    def render(self):
        if not self.doc:return
        doc=pdf.open(stream=self.candidate) if self.candidate else self.doc
        p=doc[self.index];self.zoom=min(self.zoom,(14000000/p.rect.get_area())**.5)
        pix=p.get_pixmap(matrix=pdf.Matrix(self.zoom,self.zoom),alpha=False)
        image=QImage(pix.samples,pix.width,pix.height,pix.stride,QImage.Format_RGB888).copy()
        self.canvas.setPixmap(QPixmap.fromImage(image));self.canvas.setFixedSize(image.size());self.canvas.hover=None
        self.zoomtext.setText(f'{self.zoom:.0%}'); self.canvas.update()

    def scale(self,val):
        if not self.doc:return
        self.zoom=min(5,max(.08,val));self.render()

    def fit(self):self.scale((self.scroll.viewport().width()-32)/self.doc[self.index].rect.width)

    def go(self,n):
        if not self.doc or n==self.index or not 0<=n<len(self.doc):return
        if not self.discard():
            self.page.blockSignals(True);self.page.setValue(self.index+1);self.page.blockSignals(False);return
        self.index=n;self.refresh(True)

    def regroup(self):
        if not self.doc:return
        if self.discard():self.refresh()
        else:
            self.scope.blockSignals(True);self.scope.setCurrentIndex(1-self.scope.currentIndex());self.scope.blockSignals(False)

    def reset(self,render=True):
        self.timer.stop();self.changing=True;self.pending=False;self.selected=self.candidate=None;self.add.setChecked(False);self.editor.clear()
        self.details.setText('Click a text box on the page.');self.note.setText('Changes preview on the page before you apply them.');self.note.setStyleSheet('')
        for w in self.controls:w.setEnabled(False)
        self.changing=False
        if render:self.render();self.refresh_buttons()

    def select(self,item):
        if not self.discard():return
        self.reset(); self.changing=True;self.selected=item;self.r=item
        if item.kind=='OCR':
            first=next(z for z in self.scans[self.index] if z.box==item.rows[0])
            match=e.match_scan(self.doc[self.index],first)
            self.r=e.replace(match,box=item.box,rows=item.rows,text=item.text,leading=item.leading)
        r=self.r
        if not self.loaded_fonts:self.font.addItems(sorted(e.installed(),key=str.casefold));self.loaded_fonts=True
        self.details.setText(f'{r.kind}  /  {r.font}  /  {r.size:.2f} pt'+('  ·  estimated' if r.kind=='OCR' else ''))
        for w in self.controls:w.setEnabled(True)
        self.remove.setEnabled(r.kind!='New');self.editor.setPlainText(r.text.replace('\xa0',' '));self.font.setCurrentIndex(0);self.pt.setValue(r.size)
        self.width.setMaximum(max(1,self.doc[self.index].cropbox.width-r.origin[0]));self.width.setValue(e.available(self.doc[self.index],r,self.items) if r.kind!='New' else r.box.width)
        self.mode.setCurrentIndex(0);self.align.setCurrentIndex(0);self.set_color(r.color);self.changing=False
        self.editor.setFocus();self.editor.selectAll();self.canvas.update();self.commit.setEnabled(False)
        self.note.setText('Type a replacement to preview the result.' if not r.angle else 'Rotated text is read-only.')

    def set_color(self,c):
        self.color=c;value=f'#{c:06X}';self.colorbtn.setText(value);self.colorbtn.setStyleSheet(f'border-bottom:4px solid {value};')

    def pick_color(self):
        c=QColorDialog.getColor(QColor(f'#{self.color:06x}'),self)
        if c.isValid():self.set_color(c.rgb()&0xffffff);self.changed()

    def load_font(self):
        name,_=QFileDialog.getOpenFileName(self,'Select a font','','Fonts (*.ttf *.otf)')
        if name:self.font.addItem(Path(name).name,name);self.font.setCurrentIndex(self.font.count()-1)

    def changed(self):
        if self.changing or not self.selected:return
        self.pending=True;self.candidate=None;self.timer.start(420);self.note.setText('Updating preview…');self.commit.setEnabled(True);self.refresh_buttons()

    def preview(self):
        self.timer.stop()
        if not self.selected or not self.pending:return
        choice=(self.font.currentData() or self.font.currentText()) if self.font.currentIndex() else ''
        try:
            text=self.editor.toPlainText()
            if not text.strip() and self.r.kind=='New':raise ValueError('Enter some text first.')
            self.candidate,info=e.edited(self.current,self.index,self.r,text,choice,self.pt.value(),self.color,self.width.value(),self.mode.currentText(),self.align.currentText(),self.items)
            self.note.setText('Preview  /  '+info);self.note.setStyleSheet('color:#93550b;' if 'Substitute' in info else 'color:#087965;');self.commit.setEnabled(True)
        except Exception as exc:
            self.candidate=None;self.note.setText(str(exc));self.note.setStyleSheet('color:#ad3333;');self.commit.setEnabled(False)
        self.render()

    def snapshot(self):return self.current,self.index,self.scans.copy()

    def remember(self):
        self.back.append(self.snapshot()); self.forward.clear(); self.dirty=True
        while len(self.back)>1 and (len(self.back)>25 or sum(len(x[0]) for x in self.back)>210_000_000): self.back.pop(0)

    def apply(self):
        if not self.pending:return
        if not self.candidate:self.preview()
        if not self.candidate:return
        self.remember();self.current=self.candidate;self.doc=pdf.open(stream=self.current)
        if self.selected.kind=='OCR':self.scans[self.index]=[x for x in self.scans[self.index] if x.box not in self.selected.rows]
        self.refresh();self.status.setText('Edit applied.   •   Undo is available.   •   Use Save a copy to write your PDF.')

    def delete(self):
        if QMessageBox.question(self,'Delete text','Remove the selected text from the working copy?',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            self.editor.clear();self.changed();self.apply()

    def restore(self,src,dst):
        if not src or not self.discard():return
        dst.append(self.snapshot());self.current,self.index,self.scans=src.pop();self.doc=pdf.open(stream=self.current);self.dirty=True;self.refresh()

    def undo(self):self.restore(self.back,self.forward)
    def redo(self):self.restore(self.forward,self.back)

    def recognize(self,all_pages=False):
        if not self.discard():return
        self.reset();indices=list(range(len(self.doc))) if all_pages else [self.index];updated={}
        progress=QProgressDialog('Recognizing…','Stop after page',0,len(indices),self);progress.setMinimumDuration(0);progress.setWindowModality(Qt.WindowModal)
        progress.setWindowTitle('Offline OCR');progress.show()
        try:
            for j,i in enumerate(indices):
                progress.setValue(j);progress.setLabelText(f'Reading page {i+1}…');QApplication.processEvents()
                if progress.wasCanceled():break
                updated[i]=e.ocr(self.doc[i],['eng','ben','eng+ben'][self.lang.currentIndex()])
        except Exception as ex:self.error(ex)
        finally:progress.close()
        if updated:
            self.remember();self.scans.update(updated);self.refresh();n=sum(map(len,updated.values()))
            self.status.setText(f'OCR found {n} image text lines on {len(updated)} page(s).   •   Review amber boxes for recognition errors.')

    def search(self):
        term=self.find.text().strip().casefold()
        if not term or not self.doc or not self.discard():return
        start=self.items.index(self.selected)+1 if self.selected in self.items else 0
        for offset in range(len(self.doc)+1):
            i=(self.index+offset)%len(self.doc);items=self.items if i==self.index else e.regions(self.doc[i],self.scope.currentIndex()==1)+(e.group_rows(self.scans.get(i,[])) if self.scope.currentIndex() else self.scans.get(i,[]))
            for k,r in enumerate(items):
                if offset==0 and k<start:continue
                if term in r.text.replace('\xa0',' ').casefold():
                    self.reset(False);self.go(i);self.select(self.items[k]);center=(r.box*self.doc[i].rotation_matrix).tl*self.zoom
                    self.scroll.ensureVisible(round(center.x),round(center.y),100,100);return
        self.status.setText('No match in editable text. Run OCR first on scanned pages.')

    def export(self,path):
        path=Path(path).resolve()
        if path==self.path or (path.exists() and path.samefile(self.path)):raise ValueError('Choose a different file. The original is protected.')
        data=e.searchable(self.current,self.scans) if self.scans and self.layer.isChecked() else self.current
        fd,temp=tempfile.mkstemp(dir=path.parent,suffix='.pdf')
        try:
            with os.fdopen(fd,'wb') as fp:fp.write(data)
            with pdf.open(temp) as check:
                if len(check)!=len(self.doc):raise ValueError('Page count mismatch. No file written.')
                check[self.index].get_pixmap(matrix=pdf.Matrix(.2,.2))
            os.replace(temp,path)
        finally:Path(temp).unlink(missing_ok=True)
        self.dirty=False;self.refresh_buttons();self.status.setText('Saved  •  '+str(path))

    def save_as(self):
        if not self.doc:return
        if self.pending:
            self.apply()
            if self.pending:return
        name,_=QFileDialog.getSaveFileName(self,'Save an edited copy',str(self.path.with_name(self.path.stem+' - edited.pdf')),'PDF document (*.pdf)')
        if name:
            try:
                if not name.lower().endswith('.pdf'):
                    name+='.pdf'
                    if Path(name).exists():
                        answer=QMessageBox.question(self,'Replace file?',
                            f'{Path(name)} already exists.\nReplace it?',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)
                        if answer!=QMessageBox.Yes:return
                self.export(name)
            except Exception as exc:self.error(exc)


def main():
    app=QApplication(sys.argv);app.setStyle('Fusion');app.setApplicationName('Folio PDF Editor')
    def failure(kind,value,tb):
        logging.error('UI exception',exc_info=(kind,value,tb));QMessageBox.critical(None,'Folio',str(value))
    sys.excepthook=failure
    window=Window(); window.showMaximized()
    if len(sys.argv)>1 and sys.argv[1]=='--self-test':
        window.load(HOME/'Try Folio.pdf');app.processEvents();assert window.items
        window.go(1);window.recognize();assert window.scans.get(1);window.dirty=False;window.close();return 0
    if len(sys.argv)>1:window.try_load(Path(sys.argv[1]))
    return app.exec()

if __name__=='__main__':
    logging.basicConfig(filename=HOME/'Folio.log',level=logging.ERROR)
    sys.exit(main())
