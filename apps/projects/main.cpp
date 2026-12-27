#include "projects.h"

#include <QCoreApplication>
#include <QFile>
#include <QJsonDocument>
#include <cstdio>

using Driftlark::Projects;

static QJsonObject dispatch(const Projects &projects, const QStringList &args)
{
    if (args.isEmpty())
        return {{"ok", false}, {"code", "usage"}};

    const auto command = args.first();
    if (command == "list" && args.size() <= 2)
        return projects.list(args.value(1));
    if (command == "recover" && args.size() == 1)
        return projects.recover();
    if (command == "launch" && args.size() >= 2) {
        auto apps = args.mid(2);
        const bool partial = apps.removeOne("--allow-partial");
        return projects.launch(args.at(1), apps, partial);
    }
    bool numeric = false;
    const int revision = args.value(1).toInt(&numeric);
    if (numeric && revision >= 0) {
        if (command == "remove" && args.size() == 3)
            return projects.remove(args.at(2), revision);
        if (command == "put" && args.size() == 2) {
            QFile input;
            if (input.open(stdin, QIODevice::ReadOnly)) {
                const auto data = input.read(65537);
                const auto parsed = QJsonDocument::fromJson(data);
                if (data.size() <= 65536 && parsed.isObject())
                    return projects.put(parsed.object(), revision);
            }
            return {{"ok", false}, {"code", "invalid_json"}};
        }
    }
    return {{"ok", false}, {"code", "usage"}};
}

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    const auto result = dispatch(Projects{}, QCoreApplication::arguments().mid(1));
    QFile output;
    if (!output.open(stdout, QIODevice::WriteOnly))
        return 1;
    const auto data = QJsonDocument(result).toJson(QJsonDocument::Compact) + '\n';
    if (output.write(data) != data.size() || !output.flush())
        return 1;
    return result.value("ok").toBool() ? 0 : 1;
}
