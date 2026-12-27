// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QStringList>

namespace DriftlarkDisks
{
inline QJsonObject request( const QStringList& arguments )
{
    QProcess process;
    process.start( QStringLiteral( "/usr/bin/driftlark-installer-disks" ), arguments );
    if ( !process.waitForStarted() )
        return {};
    if ( !process.waitForFinished( 45000 ) )
    {
        process.kill();
        process.waitForFinished();
        return {};
    }
    if ( process.exitStatus() != QProcess::NormalExit || process.exitCode() != 0 )
        return {};
    const auto body = QJsonDocument::fromJson( process.readAllStandardOutput() ).object();
    return body.value( "ok" ).toBool() ? body : QJsonObject {};
}

inline QJsonObject entry( const QString& path )
{
    // Keep the identities from the initial enumeration through confirmation.
    static const QJsonArray eligible = request( { "list" } ).value( "disks" ).toArray();
    for ( const auto& value : eligible )
    {
        const auto disk = value.toObject();
        if ( disk.value( "path" ).toString() == path )
            return disk;
    }
    return {};
}

inline bool verify( const QString& path, const QString& confirmation )
{
    return !confirmation.isEmpty()
        && request( { "verify", "--", path, confirmation } ).value( "ok" ).toBool();
}
} // namespace DriftlarkDisks
