#pragma once

#include <QDir>
#include <QFile>
#include <QFutureWatcher>
#include <QObject>
#include <QtConcurrent/QtConcurrentRun>

// Read only on a navigation press. Never block the compositor on sensor startup.
class MeizuPressure final : public QObject {
    Q_OBJECT

  public:
    explicit MeizuPressure(QObject *parent) : QObject(parent) {
        QFile config(QStringLiteral("/etc/meizu20/mback-threshold"));
        if (!config.open(QIODevice::ReadOnly))
            return;
        bool ok = false;
        const int threshold = config.readLine(16).trimmed().toInt(&ok);
        if (!ok || threshold <= 0 || threshold > 32767)
            return;
        const QDir driver(QStringLiteral("/sys/bus/i2c/drivers/meizu-cs-m68"));
        const auto devices = driver.entryList({QStringLiteral("*-0072")}, QDir::Dirs);
        if (devices.size() != 1)
            return;
        m_path = driver.filePath(devices.first() + QStringLiteral("/pressure"));
        m_threshold = threshold;
    }

    Q_INVOKABLE void begin() {
        m_pending = false;
        if (m_path.isEmpty() || m_read.isRunning())
            return;
        m_pending = true;
        m_read.setFuture(QtConcurrent::run([path = m_path]() {
            QFile sensor(path);
            if (!sensor.open(QIODevice::ReadOnly))
                return -1;
            bool ok = false;
            const int value = sensor.readLine(32).trimmed().toInt(&ok);
            return ok ? qMax(0, value) : -1;
        }));
    }

    Q_INVOKABLE void cancel() { m_pending = false; }

    // Consume once. A failed read or a tap shorter than startup keeps the normal action.
    Q_INVOKABLE int finish() {
        if (!m_pending || !m_read.isFinished())
            return -1;
        m_pending = false;
        const int value = m_read.result();
        if (value < 0)
            return -1;
        return value >= m_threshold ? 1 : 0;
    }

  private:
    QString m_path;
    QFutureWatcher<int> m_read;
    int m_threshold = 0;
    bool m_pending = false;
};
