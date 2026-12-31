// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QCoreApplication>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QTimer>
#include <QUrl>

// Read-only research component. No shell, privileged process or bundle extraction.
class UpgradeProbe : public QObject {
    Q_OBJECT
public:
    explicit UpgradeProbe(QObject *parent = nullptr) : QObject(parent) {
        timeout.setSingleShot(true);
        connect(&timeout, &QTimer::timeout, &process, &QProcess::kill);
        connect(&process, &QProcess::errorOccurred, this, [this](QProcess::ProcessError e) {
            if (e == QProcess::FailedToStart) fail();
        });
        connect(&process, &QProcess::finished, this, [this](int code, QProcess::ExitStatus status) {
            timeout.stop();
            const auto result = QJsonDocument::fromJson(process.readAllStandardOutput()).object();
            if (status != QProcess::NormalExit || (code != 0 && !result.contains("error")) || result.isEmpty())
                fail();
            else
                emit finished(result.toVariantMap());
        });
    }
    Q_INVOKABLE void inspect(const QUrl &url) {
        if (process.state() != QProcess::NotRunning) return;
        const QFileInfo file(url.toLocalFile());
        if (!url.isLocalFile() || !file.isFile() || file.suffix() != "m20") {
            fail();
            return;
        }
        timeout.start(60000);
        process.start("/usr/bin/python3", {"-I", QCoreApplication::applicationDirPath() + "/../libexec/meizu20-update-study",
                                          "inspect", "--", file.absoluteFilePath()});
    }
signals:
    void finished(const QVariantMap &report);
private:
    void fail() {
        timeout.stop();
        emit finished({{"error", QStringLiteral("无法读取升级包，请重新选择。")}});
    }
    QProcess process;
    QTimer timeout;
};
