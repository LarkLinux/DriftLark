#pragma once

#include <QJsonObject>
#include <QString>
#include <QStringList>
#include <functional>

namespace Driftlark {

// A GUI can use this class directly or invoke the JSON command-line frontend.
// Call launch off the GUI thread. Results use stable, untranslated error codes.
class Projects
{
public:
    using Spawn = std::function<bool(const QString &, const QStringList &, const QString &)>;
    explicit Projects(QString path = {}, Spawn spawn = {});

    QJsonObject list(const QString &query = {}) const;
    QJsonObject put(QJsonObject project, int revision) const;
    QJsonObject remove(const QString &id, int revision) const;
    QJsonObject recover() const;
    QJsonObject launch(const QString &id, const QStringList &apps = {}, bool allowPartial = false) const;

private:
    using Edit = std::function<QString(QJsonObject &)>;
    QJsonObject edit(int revision, const Edit &operation) const;
    QString m_path;
    Spawn m_spawn;
};

} // namespace Driftlark
