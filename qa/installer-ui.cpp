// SPDX-License-Identifier: GPL-3.0-or-later
// Run on a Qt 6 build machine from the project root. No device access.
#include "../installer/ui/Shell.h"
#include "../installer/ui/LanguageForm.h"
#include <QStackedWidget>
#include <QDir>
#include <QDebug>

int main(int argc,char** argv)
{
    QApplication app(argc,argv);
    if (argc!=2) return 1;
    const QDir dir(QString::fromLocal8Bit(argv[1]));
    QLocale::setDefault(QLocale(QLocale::Russian));
    QComboBox source;
    source.addItems({"Русский","Українська","English","Deutsch","Español","Italiano"});
    source.setItemData(1,"Ukrainian",Qt::UserRole);
    auto* stack=new QStackedWidget;
    auto* welcome=new QWidget;
    auto* row=new QHBoxLayout(welcome);
    row->setContentsMargins(0,0,0,0);
    auto* form=new Driftlark::LanguageForm(&source,new QWidget,welcome,Qt::UserRole);
    row->addWidget(form);
    row->addStretch();
    stack->addWidget(welcome);
    auto* second=new QWidget;
    second->setMinimumSize(750,525);
    stack->addWidget(second);
    auto* nav=new QWidget;
    auto* buttons=new QHBoxLayout(nav);
    buttons->setContentsMargins(0,0,0,0);
    auto* cancel=new QPushButton("Отмена");
    cancel->setObjectName("view-button-cancel");
    buttons->addWidget(cancel);
    buttons->addStretch();
    auto* next=new QPushButton("Далее →");
    next->setObjectName("view-button-next");
    buttons->addWidget(next);
    Driftlark::Shell shell(stack,nav,nullptr,"artwork/wing.png","artwork/driftlark.png");
    shell.show();
    shell.setStep(0);
    for(auto size:{QSize(1440,900),QSize(1366,768),QSize(1920,1080),QSize(1024,768),QSize(1280,720)}) {
        shell.resize(size);
        app.processEvents();
        app.processEvents();
        auto* viewport=shell.findChild<QScrollArea*>();
        if(viewport->horizontalScrollBar()->maximum() || viewport->verticalScrollBar()->maximum()){
            qWarning()<<"Unwanted outer scrolling at"<<size;
            return 9;
        }
        if(shell.size()!=size || !next->isVisible() || !shell.rect().contains(next->mapTo(&shell,next->rect().center()))) return 2;
        if(!shell.grab().save(dir.filePath(QString::number(size.width())+".png"))) return 3;
    }
    auto* search=form->findChild<QLineEdit*>();
    auto* list=form->findChild<QListWidget*>();
    search->setText("ukrain");
    if (!list->item(0)->isHidden() || list->item(1)->isHidden()) return 4;
    list->setCurrentRow(1);
    if(source.currentIndex()!=1) return 5;
    search->clear();
    source.setCurrentIndex(3);
    if(list->currentRow()!=3) return 6;
    QTimer::singleShot(100,[&]{
        auto* dialog=qobject_cast<QDialog*>(QApplication::activeModalWidget());
        if(!dialog) qFatal("Missing appearance dialog");
        dialog->findChild<QComboBox*>()->setCurrentIndex(1);
        for(auto* slider:dialog->findChildren<QSlider*>()) slider->setValue(slider->maximum()-1);
        dialog->accept();
    });
    shell.findChild<QPushButton*>("appearance")->click();
    if(app.font().pixelSize()!=19) return 7;
    stack->setCurrentIndex(1);
    shell.setStep(1);
    app.processEvents();
    if(!next->isVisible() || !shell.rect().contains(next->mapTo(&shell,next->rect().center()))) return 8;
    for(int i=2;i<=7;++i) {
        auto* page=new QWidget;
        auto* layout=new QVBoxLayout(page);
        if(i==2) { auto* edit=new QLineEdit;edit->setObjectName("LE_TestKeyboard");layout->addWidget(edit); }
        if(i==3) { auto* box=new QCheckBox;box->setObjectName("m_encryptCheckBox");layout->addWidget(box); }
        if(i==4) for(auto name:{"textBoxLoginName","textBoxHostname"}) {
            auto* input=new QLineEdit; input->setObjectName(name);layout->addWidget(input);
        }
        if(i==5) {auto* summary=new QLabel;summary->setObjectName("summaryTitle");layout->addWidget(summary);}
        if(i==6) {auto* bar=new QProgressBar;bar->setObjectName("exec-progress");bar->setValue(47);layout->addWidget(bar);}
        if(i==7) {auto* box=new QCheckBox;box->setObjectName("restartCheckBox");layout->addWidget(box);}
        stack->addWidget(page);
        stack->setCurrentIndex(i);
        shell.setStep(i);
        app.processEvents();
        auto* progress=shell.findChild<QLabel*>("stepNumber");
        if(!progress || !progress->isVisible() || progress->text().isEmpty()) return 13;
        if(i<6 && !progress->text().contains(QString::number(i+1))) return 14;
        auto* heading=shell.findChild<QLabel*>("pageTitle");
        if(!heading || !heading->isVisible() || heading->text().isEmpty()) return 10;
        if(i==6 && shell.findChild<QLabel*>("pageContext")->text()!="47 %") return 11;
        if(i==5 && !page->findChild<QLabel*>()->wordWrap()) return 12;
    }
    qInfo()<<"Desktop shell checks passed";
}
