// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QApplication>
#include <QComboBox>
#include <QLabel>
#include <QStyledItemDelegate>
#include <QPainter>
#include <QLineEdit>
#include <QListWidget>
#include <QLocale>
#include <QVBoxLayout>

namespace Driftlark {
class LanguageRow final : public QStyledItemDelegate
{
public:
    using QStyledItemDelegate::QStyledItemDelegate;
    void paint(QPainter* p,const QStyleOptionViewItem& opt,const QModelIndex& index) const override
    {
        QStyledItemDelegate::paint(p,opt,index);
        if (!(opt.state & QStyle::State_Selected)) return;
        p->save();
        p->setRenderHint(QPainter::Antialiasing);
        p->translate(opt.rect.right()-24,opt.rect.center().y());
        p->setPen(QPen(QApplication::palette().highlight().color(),2));
        p->drawLine(-7,0,-2,5);
        p->drawLine(-2,5,8,-6);
        p->restore();
    }
};

class LanguageForm final : public QWidget
{
    QLabel* title = new QLabel;
    QLineEdit* search = new QLineEdit;
    QListWidget* languages = new QListWidget;
    QLabel* empty = new QLabel;
public:
    LanguageForm(QComboBox* source,QWidget* checks,QWidget* parent,int englishRole) : QWidget(parent)
    {
        setObjectName("driftForm");
        auto* layout=new QVBoxLayout(this);
        layout->setContentsMargins(0,0,0,0);
        layout->setSpacing(12);
        layout->addStretch(1);
        title->setObjectName("languageTitle");
        title->setWordWrap(true);
        layout->addWidget(title);
        layout->addWidget(checks);
        search->setClearButtonEnabled(true);
        search->addAction(QIcon::fromTheme(QStringLiteral("edit-find")),QLineEdit::LeadingPosition);
        layout->addWidget(search);
        layout->addWidget(empty);
        empty->hide();
        languages->setObjectName("languages");
        languages->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
        languages->setVerticalScrollMode(QAbstractItemView::ScrollPerPixel);
        languages->setMinimumHeight(132);
        languages->setMaximumHeight(250);
        languages->setUniformItemSizes(true);
        languages->setItemDelegate(new LanguageRow(languages));
        layout->addWidget(languages,4);
        layout->addStretch(1);
        for (int i=0;i<source->count();++i)
            languages->addItem(source->itemText(i));
        languages->setCurrentRow(source->currentIndex());
        connect(languages,&QListWidget::currentRowChanged,source,[source](int index){
            if (index>=0) source->setCurrentIndex(index);
        });
        connect(source,&QComboBox::currentIndexChanged,this,[this](int row){
            if (row!=languages->currentRow()) languages->setCurrentRow(row);
        });
        connect(search,&QLineEdit::textChanged,this,[this,source,englishRole](const QString& text){
            int matches=0;
            for(int i=0;i<languages->count();++i){
                auto* item=languages->item(i);
                const auto english=source->itemData(i,englishRole).toString();
                bool match=item->text().contains(text.trimmed(),Qt::CaseInsensitive)
                    || english.contains(text.trimmed(),Qt::CaseInsensitive);
                item->setHidden(!match);
                if(match) ++matches;
            }
            empty->setVisible(!matches);
        });
        setFocusProxy(search);
        translate();
    }

    void translate()
    {
        const auto lang=QLocale().language();
        const bool ru=lang==QLocale::Russian, uk=lang==QLocale::Ukrainian;
        title->setText(ru?"Выберите язык":uk?"Виберіть мову":"Choose a language");
        search->setPlaceholderText(ru?"Поиск языка":uk?"Пошук мови":"Search languages");
        search->setAccessibleName(search->placeholderText());
        languages->setAccessibleName(title->text());
        empty->setText(ru?"Язык не найден":uk?"Мову не знайдено":"No languages found");
    }
};
}
