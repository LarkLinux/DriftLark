#include "projects.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QLockFile>
#include <QMimeDatabase>
#include <QProcess>
#include <QSaveFile>
#include <QStandardPaths>
#include <QUuid>
#include <limits>
#include <utility>

namespace Driftlark {
namespace {
const QStringList applications = {"larkfiles", "kate", "konsole"};

// Profiles written before LarkFiles used the old file manager as the action ID.
QString canonicalApp(const QString &app)
{
    return app == "dolphin" ? QStringLiteral("larkfiles") : app;
}
constexpr qint64 maxProfileSize = 4 * 1024 * 1024;

QJsonObject failure(const QString &code)
{
    return {{"ok", false}, {"code", code}};
}

bool hasNull(const QString &value)
{
    return value.contains(QChar::Null);
}

bool relativeDocument(const QString &value)
{
    if (value.isEmpty())
        return true;
    const auto clean = QDir::cleanPath(value);
    return !QDir::isAbsolutePath(value) && !hasNull(value) && clean != "."
        && clean != ".." && !clean.startsWith("../");
}

QString checkedDocument(const QString &root, const QString &relative)
{
    if (relative.isEmpty() || !relativeDocument(relative))
        return {};
    const QFileInfo file(QDir(root).filePath(relative));
    const auto canonical = file.canonicalFilePath();
    const auto prefix = QDir(root).absolutePath();
    const auto boundary = prefix.endsWith('/') ? prefix : prefix + '/';
    if (!file.isFile() || !file.isReadable() || !canonical.startsWith(boundary))
        return {};
    const auto mime = QMimeDatabase().mimeTypeForFile(canonical, QMimeDatabase::MatchContent);
    if (!(mime.inherits("text/plain") || mime.name() == "application/x-zerosize"
          || mime.name() == "inode/x-empty" || mime.name() == "application/json"
          || mime.name() == "application/xml"))
        return {};
    return canonical;
}

bool validRecord(const QJsonObject &record)
{
    const auto id = record.value("id").toString();
    const auto name = record.value("name").toString();
    const auto root = record.value("rootPath").toString();
    const auto document = record.value("document");
    const auto apps = record.value("apps").toArray();
    if (QUuid(id).isNull() || id != QUuid(id).toString(QUuid::WithoutBraces)
        || name.trimmed().isEmpty() || name.toUcs4().size() > 64 || hasNull(name)
        || !QDir::isAbsolutePath(root) || hasNull(root) || !document.isString()
        || !relativeDocument(document.toString()) || !record.value("pinned").isBool()
        || apps.isEmpty())
        return false;
    QStringList seen;
    for (const auto &app : apps) {
        const auto key = canonicalApp(app.toString());
        if (!applications.contains(key) || seen.contains(key))
            return false;
        seen.append(key);
    }
    return document.toString().isEmpty() || seen.contains("kate");
}

QJsonObject readProfile(const QString &path)
{
    QFile file(path);
    if (!file.exists() && !QFileInfo(path).isSymLink())
        return {{"schemaVersion", 1}, {"revision", 0}, {"projects", QJsonArray{}}};
    if (!QFileInfo(path).isFile() || QFileInfo(path).isSymLink() || !file.open(QIODevice::ReadOnly))
        return failure("storage_unavailable");
    const auto bytes = file.read(maxProfileSize + 1);
    if (file.error() != QFileDevice::NoError)
        return failure("storage_unavailable");
    auto object = QJsonDocument::fromJson(bytes).object();
    const auto version = object.value("schemaVersion");
    const auto revision = object.value("revision").toInt(-1);
    if (bytes.size() > maxProfileSize || !version.isDouble() || version.toInt() < 1)
        return failure("profile_corrupt");
    if (version.toInt() != 1) {
        return {{"ok", true}, {"readOnly", true}, {"code", "schema_unsupported"},
                {"schemaVersion", version}, {"profile", object}};
    }
    if (!object.value("projects").isArray() || (object.contains("revision") && revision < 0))
        return failure("profile_corrupt");
    QStringList seen;
    for (const auto &entry : object.value("projects").toArray()) {
        const auto record = entry.toObject();
        const auto id = record.value("id").toString();
        if (!validRecord(record) || seen.contains(id))
            return failure("profile_corrupt");
        seen.append(id);
    }
    if (!object.contains("revision"))
        object.insert("revision", 0);
    return object;
}

bool writeProfile(const QString &path, const QJsonObject &object)
{
    QSaveFile file(path);
    const auto bytes = QJsonDocument(object).toJson(QJsonDocument::Indented);
    return bytes.size() <= maxProfileSize && file.open(QIODevice::WriteOnly)
        && file.setPermissions(QFileDevice::ReadOwner | QFileDevice::WriteOwner)
        && file.write(bytes) == bytes.size() && file.commit();
}

QJsonObject findProject(const QJsonArray &records, const QString &id)
{
    for (const auto &entry : records) {
        if (entry.toObject().value("id").toString() == id)
            return entry.toObject();
    }
    return {};
}

QString canonicalFolder(const QString &path)
{
    QFileInfo folder(path);
    if (!folder.isDir() || !folder.isReadable() || !folder.isExecutable())
        return {};
    return folder.canonicalFilePath();
}
} // namespace

Projects::Projects(QString path, Spawn spawn)
    : m_path(path.isEmpty()
          ? QStandardPaths::writableLocation(QStandardPaths::ConfigLocation) + "/driftlark/projects.json"
          : std::move(path)),
      m_spawn(std::move(spawn))
{
    if (!m_spawn) {
        m_spawn = [](const QString &command, const QStringList &arguments, const QString &directory) {
            return QProcess::startDetached(command, arguments, directory);
        };
    }
}

QJsonObject Projects::list(const QString &query) const
{
    auto profile = readProfile(m_path);
    if (profile.contains("code"))
        return profile;
    QJsonArray matches;
    for (const auto &record : profile.value("projects").toArray()) {
        if (record.toObject().value("name").toString().contains(query, Qt::CaseInsensitive))
            matches.append(record);
    }
    profile.insert("projects", matches);
    profile.insert("ok", true);
    return profile;
}

QJsonObject Projects::edit(int revision, const Edit &operation) const
{
    if (!QDir().mkpath(QFileInfo(m_path).absolutePath()))
        return failure("storage_unavailable");
    QLockFile lock(m_path + ".lock");
    if (!lock.tryLock())
        return failure(lock.error() == QLockFile::LockFailedError ? "profile_busy" : "storage_unavailable");
    auto profile = readProfile(m_path);
    if (profile.contains("code"))
        return failure(profile.value("code").toString());
    if (profile.value("revision").toInt() != revision)
        return failure("revision_conflict");
    if (revision == std::numeric_limits<int>::max())
        return failure("revision_exhausted");

    const auto previous = profile;
    const auto error = operation(profile);
    if (!error.isEmpty())
        return failure(error);
    profile.insert("revision", revision + 1);
    if (QFileInfo::exists(m_path) && !writeProfile(m_path + ".bak", previous))
        return failure("storage_unavailable");
    if (!writeProfile(m_path, profile))
        return failure("storage_unavailable");
    profile.insert("ok", true);
    return profile;
}

QJsonObject Projects::put(QJsonObject project, int revision) const
{
    const bool creating = !project.contains("id");
    if (creating)
        project.insert("id", QUuid::createUuid().toString(QUuid::WithoutBraces));
    if (!project.contains("document"))
        project.insert("document", "");
    if (!project.contains("pinned"))
        project.insert("pinned", false);
    project.insert("name", project.value("name").toString().trimmed());
    if (!validRecord(project))
        return failure("invalid_project");

    const auto id = project.value("id").toString();
    auto result = edit(revision, [&](QJsonObject &profile) -> QString {
        auto records = profile.value("projects").toArray();
        int offset = -1;
        for (int i = 0; i < records.size(); ++i) {
            if (records.at(i).toObject().value("id").toString() == id)
                offset = i;
        }
        if (!creating && offset < 0)
            return "project_missing";
        if (creating && offset >= 0)
            return "id_conflict";
        const auto previous = offset < 0 ? QJsonObject{} : records.at(offset).toObject();
        const auto requestedRoot = project.value("rootPath").toString();
        const auto document = project.value("document").toString();
        const bool rootChanged = creating || project.value("rootPath") != previous.value("rootPath");
        const auto root = rootChanged ? canonicalFolder(requestedRoot) : requestedRoot;
        if (root.isEmpty())
            return "folder_unavailable";
        project.insert("rootPath", root);
        if (!document.isEmpty() && (rootChanged || project.value("document") != previous.value("document"))) {
            const auto resolved = checkedDocument(root, document);
            if (resolved.isEmpty())
                return "document_unavailable";
            project.insert("document", QDir(root).relativeFilePath(resolved));
        }
        if (creating)
            records.append(project);
        else
            records.replace(offset, project);
        profile.insert("projects", records);
        return {};
    });
    if (result.value("ok").toBool())
        result.insert("id", id);
    return result;
}

QJsonObject Projects::remove(const QString &id, int revision) const
{
    return edit(revision, [&](QJsonObject &profile) -> QString {
        auto records = profile.value("projects").toArray();
        for (int i = 0; i < records.size(); ++i) {
            if (records.at(i).toObject().value("id").toString() == id) {
                records.removeAt(i);
                profile.insert("projects", records);
                return {};
            }
        }
        return "project_missing";
    });
}

QJsonObject Projects::recover() const
{
    QLockFile lock(m_path + ".lock");
    if (!lock.tryLock())
        return failure("profile_busy");
    if (readProfile(m_path).value("code").toString() != "profile_corrupt")
        return failure("recovery_not_needed");
    const QString backup = m_path + ".bak";
    if (!QFileInfo::exists(backup))
        return failure("backup_unavailable");
    auto profile = readProfile(backup);
    if (profile.contains("code") || profile.value("revision").toInt() > std::numeric_limits<int>::max() - 2)
        return failure("backup_unavailable");

    const QString preserved = m_path + ".corrupt-" + QUuid::createUuid().toString(QUuid::WithoutBraces);
    QFile original(m_path);
    QSaveFile copy(preserved);
    if (!original.open(QIODevice::ReadOnly) || !copy.open(QIODevice::WriteOnly)
        || !copy.setPermissions(QFileDevice::ReadOwner | QFileDevice::WriteOwner))
        return failure("storage_unavailable");
    while (!original.atEnd()) {
        const auto bytes = original.read(64 * 1024);
        if (bytes.isEmpty() || copy.write(bytes) != bytes.size())
            return failure("storage_unavailable");
    }
    if (original.error() != QFileDevice::NoError || !copy.commit())
        return failure("storage_unavailable");

    profile.insert("revision", profile.value("revision").toInt() + 2);
    if (!writeProfile(m_path, profile))
        return failure("storage_unavailable");
    return {{"ok", true}, {"preserved", preserved}, {"revision", profile.value("revision")}};
}

QJsonObject Projects::launch(const QString &id, const QStringList &apps, bool allowPartial) const
{
    const auto profile = readProfile(m_path);
    if (profile.contains("code"))
        return failure(profile.value("code").toString());
    const auto project = findProject(profile.value("projects").toArray(), id);
    if (project.isEmpty())
        return failure("project_missing");

    QLockFile lock(m_path + ".launch-" + id);
    if (!lock.tryLock())
        return failure(lock.error() == QLockFile::LockFailedError ? "launch_busy" : "storage_unavailable");
    const auto storedRoot = project.value("rootPath").toString();
    const auto root = canonicalFolder(storedRoot);
    if (root.isEmpty() || root != storedRoot)
        return failure("folder_unavailable");
    const auto document = project.value("document").toString();
    QStringList configured;
    for (const auto &app : project.value("apps").toArray())
        configured.append(canonicalApp(app.toString()));
    const auto selected = apps.isEmpty() ? configured : apps;
    QStringList seen;
    QJsonArray results;
    bool preflightFailed = false;
    for (const auto &requested : selected) {
        const auto app = canonicalApp(requested);
        if (!configured.contains(app) || seen.contains(app))
            return failure("invalid_application");
        seen.append(app);
        const QString binary = "/usr/bin/" + app;
        QString code = "ready";
        if (!QFileInfo(binary).isExecutable())
            code = "application_unavailable";
        else if (app == "kate" && !document.isEmpty() && checkedDocument(root, document).isEmpty())
            code = "document_unavailable";
        preflightFailed |= code != "ready";
        results.append(QJsonObject{{"app", app}, {"code", code}});
    }
    if (preflightFailed && !allowPartial)
        return {{"ok", false}, {"code", "partial_confirmation_required"}, {"actions", results}};

    bool allStarted = true;
    for (int i = 0; i < results.size(); ++i) {
        auto action = results.at(i).toObject();
        const auto app = action.value("app").toString();
        if (action.value("code").toString() == "ready") {
            QStringList args;
            if (canonicalFolder(storedRoot) != root) {
                action.insert("code", "folder_unavailable");
            } else if (app == "larkfiles") {
                args << "--" << root;
            } else if (app == "konsole") {
                args << "--workdir" << root;
            } else if (!document.isEmpty()) {
                const auto path = checkedDocument(root, document);
                if (path.isEmpty())
                    action.insert("code", "document_unavailable");
                else
                    args << "--" << path;
            }
            if (action.value("code").toString() == "ready")
                action.insert("code", m_spawn(app == "konsole" && QFileInfo("/usr/bin/larkterminal").isExecutable()
                    ? QStringLiteral("/usr/bin/larkterminal") : "/usr/bin/" + app, args, root) ? "started" : "start_failed");
        }
        allStarted &= action.value("code").toString() == "started";
        results.replace(i, action);
    }
    return {{"ok", allStarted}, {"code", allStarted ? "started" : "launch_incomplete"}, {"actions", results}};
}

} // namespace Driftlark
