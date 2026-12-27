// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QCheckBox>
#include <QDateTime>
#include <QLineEdit>
#include <QListView>
#include <QProgressBar>
#include <QStackedWidget>
#include <QTimeZone>
#include <QToolButton>

namespace Driftlark {
// The native modules own their controls, validation and job state.
class PageHeader final : public QWidget
{
    QLabel* title = new QLabel;
    QLabel* detail = new QLabel;
    QLabel* context = new QLabel;
    int page=0;
    QString account;
    QString time;
    void updateContext()
    {
        context->setText(page==4 ? account : page==1 ? time : QString());
    }

    void copy()
    {
        QString heading, hint;
        switch(page) {
        case 1:
            heading=label("Region and time zone","Регион и часовой пояс","Регіон і часовий пояс");
            hint=label("Select a city on the map or in the list.","Выберите город на карте или в списке.","Виберіть місто на карті або у списку.");
            break;
        case 2:
            heading=label("Keyboard layout","Раскладка клавиатуры","Розкладка клавіатури");
            hint=label("Try typing below before you set a password.","Проверьте ввод перед созданием пароля.","Перевірте введення перед створенням пароля.");
            break;
        case 3:
            heading=label("Installation disk","Диск для установки","Диск для встановлення");
            hint=label("Installation erases all data on the selected disk.","При установке все данные на выбранном диске будут удалены.","Під час встановлення всі дані на вибраному диску буде видалено.");
            break;
        case 4:
            heading=label("Your account","Ваша учётная запись","Ваш обліковий запис");
            hint=label("Use at least 8 characters for your password.","Задайте пароль длиной от 8 символов.","Задайте пароль завдовжки від 8 символів.");
            break;
        case 5:
            heading=label("Review your settings","Проверьте настройки","Перевірте налаштування");
            hint=label("Verify the disk model and capacity before erasing it.","Сверьте модель и объём диска перед удалением данных.","Звірте модель та обсяг диска перед видаленням даних.");
            break;
        case 6:
            heading=label("Installing Driftlark","Установка Driftlark","Встановлення Driftlark");
            hint=label("Keep your computer connected to power.","Не отключайте питание компьютера.","Не вимикайте живлення комп’ютера.");
            break;
        case 7:
            heading=label("Installation result","Результат установки","Результат встановлення");
            break;
        }
        title->setText(heading);
        detail->setText(hint);
        detail->setVisible(!hint.isEmpty());
    }

    void bind(QWidget* root)
    {
        if (!root || root->property("driftBound").toBool()) return;
        root->setProperty("driftBound",true);
        if (auto* layout=root->layout()) {
            layout->setContentsMargins(0,0,0,0);
            layout->setSpacing(12);
        }
        switch(page) {
        case 1: {
            // Region and zone are the two direct selectors in LocalePage.
            const auto selectors=root->findChildren<QComboBox*>();
            if(selectors.size()!=2) break;
            auto* region=selectors.at(0);
            auto* zone=selectors.at(1);
            auto refresh=[this,region,zone] {
                
                const QByteArray id=(region->currentText()+"/"+zone->currentText()).replace(' ','_').toUtf8();
                QTimeZone tz(id);
                time=tz.isValid()?QDateTime::currentDateTimeUtc().toTimeZone(tz).toString("HH:mm"):QString();
                if(page==1) updateContext();
            };
            auto* clock=new QTimer(root);
            connect(clock,&QTimer::timeout,this,refresh);
            connect(region,&QComboBox::currentTextChanged,this,refresh);
            connect(zone,&QComboBox::currentTextChanged,this,refresh);
            clock->start(15000);
            refresh();
            break;
        }
        case 2:
            if(auto* edit=root->findChild<QLineEdit*>("LE_TestKeyboard")) {
                edit->setClearButtonEnabled(true);
                edit->setPlaceholderText(label("Test your keyboard","Проверьте раскладку","Перевірте розкладку"));
            }
            break;
        case 3:
            if(auto* box=root->findChild<QCheckBox*>("m_encryptCheckBox"))
                box->setToolTip(label("LUKS2 · system volume","LUKS2 · системный раздел","LUKS2 · системний розділ"));
            break;
        case 4: {
            auto* login=root->findChild<QLineEdit*>("textBoxLoginName");
            auto* host=root->findChild<QLineEdit*>("textBoxHostname");
            if (!login || !host) break;
            auto refresh=[this,login,host] {
                account=login->text().isEmpty()?QString():(login->text()+"@"+host->text()).left(32);
                if(page==4) updateContext();
            };
            connect(login,&QLineEdit::textChanged,this,refresh);
            connect(host,&QLineEdit::textChanged,this,refresh);
            refresh();
            break;
        }
        case 5:
            if(auto* banner=root->findChild<QLabel*>("summaryTitle"))
                banner->setWordWrap(true);
            break;
        case 6:
            if(auto* image=root->findChild<QLabel*>("image")) {
                image->setPixmap(QPixmap("/usr/share/pixmaps/driftlark.png").scaled(150,150,Qt::KeepAspectRatio,Qt::SmoothTransformation));
                image->setAlignment(Qt::AlignCenter);
            }
            if(auto* bar=root->findChild<QProgressBar*>("exec-progress")) {
                bar->setTextVisible(false);
                auto refresh=[this,bar](int value){
                    if(page==6 && bar->maximum()>0)
                        context->setText(QString::number(100*qMax(value,0)/bar->maximum())+" %");
                };
                connect(bar,&QProgressBar::valueChanged,this,refresh);
                refresh(bar->value());
            }
            break;
        case 7:
            if(auto* restart=root->findChild<QCheckBox*>("restartCheckBox"))
                restart->setIcon(QIcon::fromTheme(QStringLiteral("system-reboot")));
            break;
        }
    }

public:
    PageHeader()
    {
        auto* row=new QHBoxLayout(this);
        row->setContentsMargins(0,0,0,0);
        auto* labels=new QVBoxLayout;
        labels->setSpacing(4);
        title->setObjectName("pageTitle");
        detail->setObjectName("pageHint");
        detail->setWordWrap(true);
        context->setTextFormat(Qt::PlainText);
        context->setObjectName("pageContext");
        labels->addWidget(title);
        labels->addWidget(detail);
        row->addLayout(labels,1);
        row->addWidget(context);
    }
    void translate(){copy();}
    void change(int index,QWidget* center)
    {
        page=index;
        setVisible(index>0);
        if (page==0) return;
        copy();
        updateContext();
        detail->setProperty("warning",page==3 || page==5);
        auto* stack=center->findChild<QStackedWidget*>("viewManagerStack");
        if(!stack) stack=qobject_cast<QStackedWidget*>(center);
        if (stack) {
            auto* current=stack->currentWidget();
            if (current) current->setProperty("driftPage",index);
            bind(current);
        }
    }
};
}
