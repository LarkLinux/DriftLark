// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QApplication>
#include <QBoxLayout>
#include <QComboBox>
#include <QDialog>
#include <QLabel>
#include <QEvent>
#include <QLocale>
#include <QPainter>
#include <QPushButton>
#include <QScrollArea>
#include <QScrollBar>
#include <QSlider>
#include <QStyleFactory>
#include <QTimer>

namespace Driftlark {
inline QString label(const char* en, const char* ru, const char* uk)
{
    const auto lang = QLocale().language();
    return QString::fromUtf8(lang == QLocale::Russian ? ru : lang == QLocale::Ukrainian ? uk : en);
}

}

#include "Pages.h"

namespace Driftlark {
class Shell final : public QWidget
{
    QPixmap wing;
    QVBoxLayout* column;
    QScrollArea* scroll;
    QWidget* navigation;
    QPushButton* appearance;
    QLabel* steps[6];
    QLabel* progressText=new QLabel;
    QLabel* brand=new QLabel(QStringLiteral("DriftLark Linux"));
    PageHeader* heading=new PageHeader;
    int step = 0, accent = 0, brightness = 100, textSize = 16;

    void theme()
    {
        const char* colors[][2] = {{"#63ecff","#85baff"},{"#dbb4ff","#9baaff"},{"#72ffcd","#62cdea"}};
        const QString a = QString::fromLatin1(colors[accent][0]);
        const QString b = QString::fromLatin1(colors[accent][1]);
        QPalette pal = qApp->palette();
        pal.setColor(QPalette::Window, QColor("#091326"));
        pal.setColor(QPalette::WindowText, QColor("#f5f8ff"));
        pal.setColor(QPalette::Text, QColor("#f5f8ff"));
        pal.setColor(QPalette::PlaceholderText, QColor("#abb8d0"));
        pal.setColor(QPalette::Base, QColor("#081123"));
        pal.setColor(QPalette::AlternateBase, QColor("#102039"));
        pal.setColor(QPalette::Button, QColor("#15243b"));
        pal.setColor(QPalette::ButtonText, QColor("#f5f8ff"));
        pal.setColor(QPalette::Highlight, QColor(a));
        pal.setColor(QPalette::HighlightedText, QColor("#05112a"));
        pal.setColor(QPalette::Link, QColor(a));
        for (auto role : {QPalette::ButtonText,QPalette::Text,QPalette::WindowText})
            pal.setColor(QPalette::Disabled,role,QColor("#8997ac"));
        qApp->setPalette(pal);
        QFont f(QStringLiteral("Noto Sans"));
        f.setPixelSize(textSize);
        qApp->setFont(f);
        qApp->setStyleSheet(QStringLiteral(R"QSS(
            QPushButton {border:1px solid rgba(182,212,251,80);border-radius:16px;padding:8px 16px;
                background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 rgba(148,190,238,55),stop:1 rgba(118,157,218,26));}
            QPushButton#view-button-cancel {background:transparent;border-color:transparent;}
            QPushButton#appearance {background:rgba(166,203,255,28);}
            QPushButton#appearance:focus,QPushButton#view-button-cancel:focus {border-color:%1;}
            QPushButton:pressed {background:rgba(110,190,255,80);}
            QLabel#stepNumber {color:#d2e3ff;font-size:14px;font-weight:600;}
            QPushButton#view-button-next:enabled {background:qlineargradient(x1:0,y1:0,x2:1,y2:0.6,stop:0 %2,stop:1 %1);
                color:#04132a;min-width:108px;font-weight:600;border-color:transparent;}
            QPushButton:disabled {background:#152137;color:#8292aa;}
            QPushButton:hover:enabled,QPushButton:focus,QLineEdit:focus,QComboBox:focus {border-color:%1;}
            QPushButton#view-button-next:focus {border:2px solid white;}
            QComboBox,QLineEdit,QSpinBox {border:1px solid #536584;border-radius:12px;padding:8px 12px;background:rgba(5,13,32,178);}
            QComboBox {padding-right:24px;}
            QProgressBar {border:1px solid #35425a;border-radius:4px;text-align:center;}
            QProgressBar::chunk {background:#216282;}
            QLabel#pageTitle {font-weight:600;font-size:%3px;}
            QLabel#pageContext {color:%1;font-size:%4px;font-weight:600;}
            QLabel#pageHint {color:#c1d0e3;}
            QLabel#pageHint[warning="true"] {color:#ffd08a;}
            QWidget[driftPage="1"] QComboBox {min-width:115px;border-bottom:2px solid %2;}
            QListView#layoutSelector,QListView#variantSelector {border:1px solid #334966;border-radius:14px;background:rgba(5,13,32,168);}
            QListView#layoutSelector::item,QListView#variantSelector::item {padding:6px 10px;}
            QListView#layoutSelector::item:selected,QListView#variantSelector::item:selected {background:#12354b;color:white;border-left:3px solid %1;}
            QLineEdit#LE_TestKeyboard {border-bottom:2px solid %1;padding:10px;}
            QLabel#m_drivesLabel,QLabel#m_previewBeforeLabel,QLabel#m_previewAfterLabel {font-weight:600;}
            QLabel#m_previewAfterLabel,QLabel#deviceInfoLabel {color:%1;}
            QFrame#m_previewBeforeFrame,QFrame#m_previewAfterFrame {background:#091426;border:1px solid #37536c;border-radius:7px;}
            QFrame#m_previewAfterFrame {border-color:%2;}
            QCheckBox#m_encryptCheckBox {color:%1;font-weight:600;padding:5px;}
            QWidget[driftPage="4"] QLineEdit {padding:7px 11px;min-width:140px;}
            QLabel#labelFullNameError,QLabel#labelUsernameError,QLabel#labelHostnameError,QLabel#labelUserPasswordError,QLabel#labelRootPasswordError {color:#ffb498;}
            QCheckBox,QRadioButton {spacing:9px;}
            QCheckBox:focus,QRadioButton:focus {color:%1;}
            QLabel#summaryTitle {color:#c1d0e3;}
            QLabel#summaryItemTitle {background:#0e2036;color:%1;border-left:3px solid %1;padding:6px 12px;font-weight:600;}
            QLabel#summaryItemBody {color:#e0eafa;padding:6px;}
            QWidget#summaryStep QScrollArea {border:0;background:transparent;}
            QWidget#slideshow QTabWidget::pane {border:0;background:transparent;}
            QLabel#exec-message {color:#dce9ff;padding:6px 0;}
            QProgressBar#exec-progress {min-height:10px;max-height:10px;border:0;border-radius:5px;background:#24364e;}
            QProgressBar#exec-progress::chunk {border-radius:5px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 %2,stop:1 %1);}
            QWidget[driftPage="7"] QLabel#mainText {font-size:%4px;color:#eef7ff;}
            QCheckBox#restartCheckBox {padding:10px 18px;border-radius:8px;background:#10263a;}
            QMessageBox {background:#091326;}
            QScrollBar:vertical {width:12px;background:#0a1426;}
            QScrollBar::handle:vertical {background:#486480;border-radius:5px;min-height:25px;}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
            QLabel#brand {font-weight:600;font-size:18px;}
            QLabel#languageTitle {font-size:%3px;font-weight:500;}
            QListWidget#languages {border:1px solid #43587a;background:rgba(7,16,33,140);border-radius:16px;padding:5px;outline:0;font-size:%4px;}
            QListWidget#languages::item {padding:9px 32px 9px 12px;border:1px solid transparent;border-radius:11px;}
            QListWidget#languages::item:hover {background:#15263f;}
            QListWidget#languages::item:selected {background:rgba(59,156,236,62);color:white;border:1px solid %1;}
            QListWidget#languages:focus {border:1px solid %1;}
            QSlider::groove:horizontal {height:4px;background:#384962;}
            QSlider::handle:horizontal {width:16px;margin:-6px 0;background:%1;border-radius:8px;}
        )QSS").arg(a,b).arg(textSize+22).arg(textSize+2));
        for (int i=0;i<6;++i)
            steps[i]->setStyleSheet(QStringLiteral("background:%1;border-radius:2px;").arg(i<=step?a:QStringLiteral("#424d66")));
        update();
    }

    void customize()
    {
        QDialog dialog(this);
        dialog.setWindowTitle(appearance->text());
        auto* box = new QVBoxLayout(&dialog);
        box->setContentsMargins(24,20,24,20);
        box->setSpacing(12);
        box->addWidget(new QLabel(label("Accent","Цвет акцента","Колір акценту")));
        auto* combo = new QComboBox;
        combo->addItems({label("Ice","Ледяная бирюза","Крижана бірюза"),
                         label("Iris","Ирис","Ірис"),label("Mint","Северная мята","Північна м’ята")});
        combo->setCurrentIndex(accent);
        box->addWidget(combo);
        connect(combo,&QComboBox::currentIndexChanged,this,[this](int value){accent=value;theme();});
        auto slider = [&](const QString& title,int lo,int hi,int* state) {
            auto* control = new QSlider(Qt::Horizontal);
            control->setAccessibleName(title);
            control->setRange(lo,hi);
            control->setValue(*state);
            box->addWidget(new QLabel(title));
            box->addWidget(control);
            connect(control,&QSlider::valueChanged,this,[this,state](int value){
                if (*state==value) return;
                *state=value;
                if (state==&brightness) update(); else theme();
            });
            return control;
        };
        auto* light = slider(label("Wing brightness","Яркость крыла","Яскравість крила"),0,100,&brightness);
        auto* size = slider(label("Text size","Размер текста","Розмір тексту"),16,20,&textSize);
        auto* actions = new QHBoxLayout;
        auto* reset = new QPushButton(label("Reset","Сбросить","Скинути"));
        auto* done = new QPushButton(label("Done","Готово","Готово"));
        actions->addWidget(reset);
        actions->addStretch();
        actions->addWidget(done);
        box->addLayout(actions);
        connect(reset,&QPushButton::clicked,&dialog,[=]{combo->setCurrentIndex(0);light->setValue(100);size->setValue(16);});
        connect(done,&QPushButton::clicked,&dialog,&QDialog::accept);
        dialog.setMinimumWidth(380);
        dialog.exec();
    }

    void sizeWelcome()
    {
        if (step!=0) return;
        auto* center=scroll->widget();
        auto* form=center->findChild<QWidget*>("driftForm");
        if (!form) return;
        // Ignore height-for-width requests from the inactive partition editor.
        const auto required=QSize(form->width(),form->minimumSizeHint().height());
        center->resize(scroll->viewport()->size().expandedTo(required));
    }

    bool eventFilter(QObject* obj,QEvent* event) override
    {
        if (event->type()==QEvent::Resize || event->type()==QEvent::LayoutRequest)
            sizeWelcome();
        return QWidget::eventFilter(obj,event);
    }

    void arrange()
    {
        const bool first = step==0;
        brand->setVisible(width()>=880);
        for (int i=0;i<6;++i)
        {
            steps[i]->setVisible(step<6 && width()>=800);
            steps[i]->setFixedWidth(i==step ? 38 : 15);
        }
        const int x = width()*(first && width()>=1200 ? 107 : 55)/1000;
        const int y = height()<700 ? 6 : height()/24;
        column->setContentsMargins(x,y,x,first ? qMax(y,height()/8) : y);
        const int formWidth = qBound(380,(width()-2*x)*46/100,640);
        auto* center=scroll->widget();
        if (auto* form=center->findChild<QWidget*>("driftForm"))
        {
            // A stack normally reserves the largest hidden page. While choosing
            // the language only the form and requirement warnings need space.
            form->setFixedWidth(formWidth);
            scroll->setWidgetResizable(!first);
            sizeWelcome();
        }
        navigation->setMaximumWidth(first ? qMax(formWidth,navigation->minimumSizeHint().width()) : width()-2*x);
        if (auto* back = navigation->findChild<QPushButton*>("view-button-back"))
            back->setVisible(step>0 && step<6);
        update();
    }

    void resizeEvent(QResizeEvent* event) override
    {
        QWidget::resizeEvent(event);
        arrange();
    }
    void paintEvent(QPaintEvent*) override
    {
        QPainter p(this);
        p.fillRect(rect(),QColor("#020613"));
        p.setRenderHint(QPainter::Antialiasing);
        p.setRenderHint(QPainter::SmoothPixmapTransform);
        p.setOpacity(brightness/100.0*(step==0 ? 1.0 : step>=6 ? 0.68 : 0.53));
        const QSize s=wing.size().scaled(size(),Qt::KeepAspectRatioByExpanding);
        p.drawPixmap(QRect((width()-s.width())/2,(height()-s.height())/2,s.width(),s.height()),wing);
        p.setOpacity(1);
        QLinearGradient shade(0,0,width(),0);
        shade.setColorAt(0,QColor("#020613"));
        shade.setColorAt(0.43,QColor(2,6,19,190));
        shade.setColorAt(0.67,Qt::transparent);
        p.fillRect(rect(),shade);
        // Frame the actual widget geometry, including the scrolling editor.
        const auto margins=column->contentsMargins();
        const int inset=qMin(24,margins.left()/2);
        const int right=step==0 ? qMax(qBound(380,(width()-2*margins.left())*46/100,640),
                                         navigation->minimumSizeHint().width()) : width()-2*margins.left();
        const QRectF glass(margins.left()-inset,column->geometry().top()+margins.top()/2,
                           right+2*inset,column->geometry().height()-(margins.top()+margins.bottom())/2);
        QLinearGradient body(glass.topLeft(),glass.bottomRight());
        body.setColorAt(0,QColor(42,62,94,220));
        body.setColorAt(0.32,QColor(18,32,58,228));
        body.setColorAt(1,QColor(9,19,43,216));
        QLinearGradient edge(glass.topLeft(),glass.bottomRight());
        edge.setColorAt(0,QColor(221,241,255,158));
        edge.setColorAt(.52,QColor(109,160,223,55));
        edge.setColorAt(1,QColor(139,211,255,125));
        p.setPen(QPen(QBrush(edge),1));
        p.setBrush(QBrush(body));
        p.drawRoundedRect(glass,24,24);
    }

public:
    Shell(QWidget* center,QWidget* buttons,QWidget* parent,const QString& artwork,
          const QString& logo=QStringLiteral("/usr/share/pixmaps/driftlark.png"))
        : QWidget(parent),wing(artwork),navigation(buttons)
    {
        auto* root = new QVBoxLayout(this);
        root->setContentsMargins(0,0,0,0);
        root->setSpacing(0);
        auto* header = new QHBoxLayout;
        header->setContentsMargins(38,12,54,8);
        header->setSpacing(9);
        auto* bird = new QLabel;
        bird->setPixmap(QPixmap(logo).scaled(44,44,Qt::KeepAspectRatio,Qt::SmoothTransformation));
        header->addWidget(bird);
        brand->setObjectName("brand");
        header->addWidget(brand);
        header->addStretch();
        progressText->setObjectName("stepNumber");
        header->addWidget(progressText);
        for (auto& segment:steps) {
            segment=new QLabel;
            segment->setFixedSize(44,5);
            header->addWidget(segment);
        }
        header->addStretch();
        appearance=new QPushButton;
        appearance->setObjectName("appearance");
        appearance->setIcon(QIcon::fromTheme(QStringLiteral("preferences-desktop-color")));
        header->addWidget(appearance);
        connect(appearance,&QPushButton::clicked,this,&Shell::customize);
        root->addLayout(header);
        column = new QVBoxLayout;
        column->setSpacing(16);
        root->addLayout(column,1);
        scroll = new QScrollArea;
        scroll->setFrameShape(QFrame::NoFrame);
        scroll->setWidgetResizable(true);
        scroll->setWidget(center);
        center->layout()->setSizeConstraint(QLayout::SetNoConstraint);
        scroll->viewport()->setAutoFillBackground(false);
        scroll->setAutoFillBackground(false);
        center->setAutoFillBackground(false);
        column->addWidget(heading);
        column->addWidget(scroll,1);
        auto* footer=new QHBoxLayout;
        footer->addWidget(navigation,1);
        footer->addStretch(0);
        column->addLayout(footer);
        scroll->viewport()->installEventFilter(this);
        center->installEventFilter(this);
        setStep(0);
    }

    void translate()
    {
        heading->translate();
        progressText->setText(step<6 ? label("Step %1 of 6","Шаг %1 из 6","Крок %1 із 6").arg(step+1)
                             : step==6 ? label("Installation","Установка","Встановлення")
                                       : label("Finish","Завершение","Завершення"));
        appearance->setText(label("Appearance","Оформление","Оформлення"));
    }
    void setStep(int index)
    {
        step=qMax(0,index);
        heading->change(step,scroll->widget());
        translate();
        arrange();
        scroll->verticalScrollBar()->setValue(0);
        scroll->horizontalScrollBar()->setValue(0);

        theme();
        QTimer::singleShot(0,this,[this]{arrange();});
    }
};
}
