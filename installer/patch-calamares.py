#!/usr/bin/python3
"""Apply the Driftlark disk-selection policy to Debian Calamares 3.3.14."""
import argparse
from pathlib import Path
import shutil

HEADER = Path(__file__).with_name("DriftlarkDisks.h")


def replace(path, edits):
    contents = path.read_text()
    for old, new in edits:
        if contents.count(old) != 1:
            raise ValueError(f"unexpected Calamares source in {path.name}: {old[:80]!r}")
        contents = contents.replace(old, new)
    path.write_text(contents)


def apply(source):
    root = source / "src/modules/partition"
    shutil.copyfile(HEADER, root / "core/DriftlarkDisks.h")
    replace(root / "core/PartitionCoreModule.cpp", [
        ('#include "core/PartitionCoreModule.h"',
         '#include "core/PartitionCoreModule.h"\n#include "core/DriftlarkDisks.h"\n'
         '#include "GlobalStorage.h"\n#include "JobQueue.h"\n#include "JobExample.h"'),
        ("DeviceList devices = PartUtils::getDevices( PartUtils::DeviceType::WritableOnly );",
         """DeviceList devices;
    const auto detected = PartUtils::getDevices( PartUtils::DeviceType::WritableOnly );
    for ( auto* device : detected )
    {
        if ( device && !DriftlarkDisks::entry( device->deviceNode() ).isEmpty() )
            devices << device;
        else
            delete device;
    }"""),
        ("m_osproberLines = PartUtils::runOsprober( this->deviceModel() );", "m_osproberLines.clear();"),
        ("""PartitionCoreModule::jobs( const Config* config ) const
{
    Calamares::JobList lst;""", """PartitionCoreModule::jobs( const Config* config ) const
{
    Calamares::JobList lst;
    const auto selected = Calamares::JobQueue::instance()->globalStorage()
        ->value( "driftlarkDiskSelection" ).toMap().value( "path" ).toString();
    QStringList dirtyDisks;
    for ( const auto* info : m_deviceInfos )
        if ( info->isDirty() )
            dirtyDisks << info->device->deviceNode();
    if ( selected.isEmpty() || dirtyDisks != QStringList { selected } )
    {
        lst << Calamares::job_ptr( new Calamares::FailJob( QStringLiteral( "Disk confirmation" ) ) );
        return lst;
    }"""),
    ])
    replace(root / "core/DeviceModel.cpp", [
        ('#include "DeviceModel.h"', '#include "DeviceModel.h"\n#include "core/DriftlarkDisks.h"'),
        ("    case Qt::ToolTipRole:\n        if ( device->name().isEmpty() )",
         """    case Qt::ToolTipRole:
    {
        const auto serial = DriftlarkDisks::entry( device->deviceNode() ).value( "serialSuffix" ).toString();
        if ( !serial.isEmpty() )
            return tr( "%1 - %2 (%3, …%4)" )
                .arg( device->name(), formatByteSize( device->capacity() ), device->deviceNode(), serial );
    }
        if ( device->name().isEmpty() )"""),
    ])
    replace(root / "gui/ChoicePage.cpp", [
        ('#include "ChoicePage.h"', '#include "ChoicePage.h"\n#include "core/DriftlarkDisks.h"'),
        ("""    setModelToComboBox( m_drivesCombo, core->deviceModel() );

    connect( m_drivesCombo""",
         """    setModelToComboBox( m_drivesCombo, core->deviceModel() );
    m_drivesCombo->setCurrentIndex( -1 );

    connect( m_drivesCombo"""),
        ("""    if ( m_somethingElseButton->isHidden() && m_alongsideButton->isHidden() && m_replaceButton->isHidden()""",
         """    m_somethingElseButton->hide();
    m_alongsideButton->hide();
    m_replaceButton->hide();

    if ( m_somethingElseButton->isHidden() && m_alongsideButton->isHidden() && m_replaceButton->isHidden()"""),
        ("""ChoicePage::calculateNextEnabled() const
{
""",
         """ChoicePage::calculateNextEnabled() const
{
    if ( !m_isEfi || m_drivesCombo->currentIndex() < 0 ||
         m_config->installChoice() != InstallChoice::Erase )
        return false;
"""),
        ("""ChoicePage::onLeave()
{
    Calamares::GlobalStorage* gs = Calamares::JobQueue::instance()->globalStorage();
""",
         """ChoicePage::onLeave()
{
    Calamares::GlobalStorage* gs = Calamares::JobQueue::instance()->globalStorage();
    const auto* disk = selectedDevice();
    const auto entry = disk && m_config->installChoice() == InstallChoice::Erase
        ? DriftlarkDisks::entry( disk->deviceNode() ) : QJsonObject {};
    gs->insert( "driftlarkDiskSelection", entry.toVariantMap() );
"""),
    ])
    replace(root / "jobs/CreatePartitionTableJob.cpp", [
        ('#include "CreatePartitionTableJob.h"',
         '#include "CreatePartitionTableJob.h"\n#include "core/DriftlarkDisks.h"\n#include "GlobalStorage.h"\n#include "JobQueue.h"'),
        ("""CreatePartitionTableJob::exec()
{

    PartitionTable* table""",
         """CreatePartitionTableJob::exec()
{
    const auto selection = Calamares::JobQueue::instance()->globalStorage()
        ->value( "driftlarkDiskSelection" ).toMap();
    const auto path = m_device->deviceNode();
    if ( selection.value( "path" ).toString() != path ||
         !DriftlarkDisks::verify( path, selection.value( "confirmation" ).toString() ) )
        return Calamares::JobResult::error( tr( "The selected disk is no longer available." ),
                                            tr( "Restart the installer and select the disk again." ) );

    PartitionTable* table"""),
    ])
    replace(source / "src/calamares/main.cpp", [
        ('#include <QDir>', '#include <QDir>\n#include <QLockFile>\n#include <unistd.h>'),
        ("    CalamaresApplication a( argc, argv );", """    CalamaresApplication a( argc, argv );
    QLockFile driftlarkInstallLock( QStringLiteral( "/run/driftlark-calamares.lock" ) );
    if ( geteuid() == 0 && !driftlarkInstallLock.tryLock() )
        return 1;"""),
        ("    if ( parser.isSet( xdgOption ) )\n    {\n        Calamares::setXdgDirs();\n    }",
         """    qputenv( "XDG_CONFIG_DIRS", "/usr/share/driftlark-installer:/etc/xdg" );
    Calamares::setXdgDirs();"""),
    ])
    replace(source / "src/libcalamares/GlobalStorage.cpp", [
        ("        cDebug() << Logger::SubEntry << it.key() << '\\t' << it.value();",
         "        cDebug() << Logger::SubEntry << it.key();"),
    ])


    # Apply the native shell only after all the disk policy patches succeeded.
    ui = Path(__file__).with_name("ui")
    window = source / "src/calamares"
    welcome = source / "src/modules/welcome"
    shutil.copyfile(ui / "Pages.h", window / "Pages.h")
    shutil.copyfile(ui / "Shell.h", window / "DriftlarkShell.h")
    shutil.copyfile(ui / "LanguageForm.h", welcome / "DriftlarkLanguageForm.h")
    replace(window / "CalamaresWindow.cpp", [
        ('#include "CalamaresWindow.h"', '#include "CalamaresWindow.h"\n#include "DriftlarkShell.h"'),
        ("bottomLayout->addWidget( quit );", "bottomLayout->insertWidget( 0, quit );"),
        ("    contentsLayout->addWidget( m_viewManager->centralWidget() );",
         """    auto* shell = new Driftlark::Shell( m_viewManager->centralWidget(), navigation, baseWidget,
        QStringLiteral( "/usr/share/wallpapers/Driftlark/contents/images/1672x941.png" ) );
    contentsLayout->addWidget( shell );
    connect( m_viewManager, &Calamares::ViewManager::currentStepChanged, shell,
        [this, shell] { shell->setStep( m_viewManager->currentStepIndex() ); } );
    CALAMARES_RETRANSLATE_FOR( shell, shell->translate(); );"""),
        ("insertIf( contentsLayout, PanelSide::Top, navigation, branding->navigationSide() );", ""),
        ("insertIf( contentsLayout, PanelSide::Bottom, navigation, branding->navigationSide() );", ""),
        ("insertIf( mainLayout, PanelSide::Left, navigation, branding->navigationSide() );", ""),
        ("insertIf( mainLayout, PanelSide::Right, navigation, branding->navigationSide() );", ""),
        ("contentsLayout->count() > 1", "contentsLayout->count() > 0"),
        ("setMinimumSize( minimumSize );", "setMinimumSize( minimumSize.boundedTo( availableSize ) );"),
    ])
    replace(window / "CalamaresApplication.cpp", [
        ("m_mainwindow->showMaximized();", "m_mainwindow->showFullScreen();"),
    ])
    replace(welcome / "WelcomePage.cpp", [
        ('#include "WelcomePage.h"', '#include "WelcomePage.h"\n#include "DriftlarkLanguageForm.h"'),
        ("    initLanguages();", """    initLanguages();
    ui->languageWidget->hide();
    ui->languageIcon->hide();
    ui->mainText->hide();
    ui->horizontalLayout->setContentsMargins(0,0,0,0);
    ui->verticalLayout->removeWidget(m_checkingWidget);
    auto* form = new Driftlark::LanguageForm(ui->languageWidget, m_checkingWidget, this,
        Calamares::Locale::TranslationsModel::EnglishLabelRole);
    ui->horizontalLayout->insertWidget(0, form);
    ui->horizontalLayout->addStretch(1);
    CALAMARES_RETRANSLATE_FOR(form, form->translate(););"""),
        ("ui->languageWidget->setFocus();", """if (auto* form = findChild<QWidget*>("driftForm"))
            form->setFocus();"""),
    ])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    apply(parser.parse_args().source)
