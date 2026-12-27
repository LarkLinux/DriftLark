#include "projects.h"

#include <QDir>
#include <QFile>
#include <QJsonArray>
#include <QLockFile>
#include <QTemporaryDir>
#include <QtTest>

using Driftlark::Projects;

class ProjectsTest : public QObject {
    Q_OBJECT
private slots:
    void roundTripAndRepair();
    void unavailableFolderAndSymlink();
    void profileLock();
    void unsupportedAndCorruptProfile();
};

static QJsonObject record(const QString &root, const QString &document = {})
{
    return {{"name", "Редактор"}, {"rootPath", root}, {"document", document}, {"pinned", true},
            {"apps", QJsonArray{"dolphin", "kate", "konsole"}}};
}

static void write(const QString &path, const QByteArray &data)
{
    QFile file(path);
    QVERIFY(file.open(QIODevice::WriteOnly | QIODevice::Truncate));
    QCOMPARE(file.write(data), data.size());
}

void ProjectsTest::roundTripAndRepair()
{
    QTemporaryDir directory;
    QVERIFY(directory.isValid());
    const auto path = directory.filePath("state/projects.json");
    const QString root = directory.filePath("Проект \"A\"; $(test)");
    QVERIFY(QDir().mkdir(root));
    const QString file = "Файл с пробелами.txt";
    write(root + "/" + file, "sentinel");
    Projects projects(path);
    QCOMPARE(projects.list().value("projects").toArray().size(), 0);
    auto response = projects.put(record(root, file), 0);
    QVERIFY(response.value("ok").toBool());
    const auto id = response.value("id").toString();
    QCOMPARE(projects.list("ДАК").value("projects").toArray().size(), 1);
    QCOMPARE(projects.remove(id, 0).value("code").toString(), "revision_conflict");

    QVERIFY(QDir().rename(root, root + " new"));
    auto project = response.value("projects").toArray().first().toObject();
    project.insert("rootPath", root + " new");
    QVERIFY(projects.put(project, 1).value("ok").toBool());
    QVERIFY(projects.remove(id, 2).value("ok").toBool());
    QFile data(root + " new/" + file);
    QVERIFY(data.open(QIODevice::ReadOnly));
    QCOMPARE(data.readAll(), QByteArray("sentinel"));
#ifndef Q_OS_WIN
    QCOMPARE(QFileInfo(path).permissions() &
             (QFileDevice::ReadGroup | QFileDevice::WriteGroup | QFileDevice::ExeGroup |
              QFileDevice::ReadOther | QFileDevice::WriteOther | QFileDevice::ExeOther),
             QFileDevice::Permissions{});
#endif
}

void ProjectsTest::unavailableFolderAndSymlink()
{
    QTemporaryDir temp;
    const QString folder = temp.filePath("project");
    QVERIFY(QDir().mkdir(folder));
    write(temp.filePath("external"), "private");
    Projects projects(temp.filePath("projects.json"));
    QCOMPARE(projects.put(record(folder, "../external"), 0).value("code").toString(), "invalid_project");
#ifndef Q_OS_WIN
    QVERIFY(QFile::link(temp.filePath("external"), folder + "/link"));
    QCOMPARE(projects.put(record(folder, "link"), 0).value("code").toString(), "document_unavailable");
#endif
    const auto response = projects.put(record(folder), 0);
    QVERIFY(response.value("ok").toBool());
    QVERIFY(QDir().rename(folder, folder + "-moved"));
    QCOMPARE(projects.launch(response.value("id").toString()).value("code").toString(), "folder_unavailable");
}

void ProjectsTest::profileLock()
{
    QTemporaryDir temp;
    const auto path = temp.filePath("projects.json");
    QLockFile lock(path + ".lock");
    QVERIFY(lock.tryLock());
    QCOMPARE(Projects(path).put(record(temp.path()), 0).value("code").toString(), "profile_busy");
}

void ProjectsTest::unsupportedAndCorruptProfile()
{
    QTemporaryDir temp;
    const auto path = temp.filePath("projects.json");
    Projects projects(path);
    write(path, R"({"schemaVersion":2,"data":"keep"})");
    QVERIFY(projects.list().value("readOnly").toBool());
    QCOMPARE(projects.put(record(temp.path()), 0).value("code").toString(), "schema_unsupported");
    QFile future(path);
    QVERIFY(future.open(QIODevice::ReadOnly));
    QVERIFY(future.readAll().contains("keep"));
    future.close();
    QVERIFY(QFile::remove(path));

    QVERIFY(projects.put(record(temp.path()), 0).value("ok").toBool());
    QVERIFY(projects.put(record(temp.path()), 1).value("ok").toBool());
    write(path, "garbled original");
    QCOMPARE(projects.list().value("code").toString(), "profile_corrupt");
    const auto restored = projects.recover();
    QVERIFY(restored.value("ok").toBool());
    QFile preserved(restored.value("preserved").toString());
    QVERIFY(preserved.open(QIODevice::ReadOnly));
    QCOMPARE(preserved.readAll(), QByteArray("garbled original"));
    QCOMPARE(projects.list().value("projects").toArray().size(), 1);
}

QTEST_GUILESS_MAIN(ProjectsTest)
#include "projects_test.moc"
