// SPDX-License-Identifier: GPL-3.0-or-later
#include <effect/offscreeneffect.h>
#include <effect/effecthandler.h>
#include <effect/effectwindow.h>
#include <scene/itemgeometry.h>
#include <QDBusConnection>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <algorithm>
#include <cmath>
#include <QLoggingCategory>
Q_LOGGING_CATEGORY(genieLog, "driftlark.genie", QtWarningMsg)

namespace KWin {
using Ms = std::chrono::milliseconds;
class LarkGenie final : public OffscreenEffect {
    Q_OBJECT
    struct Flight {
        EffectWindowVisibleRef ref;
        QRectF target;
        Ms last{0};
        double phase=0;
        bool hiding=true;
        bool side=false;
    };
    QHash<EffectWindow *,Flight> flights;
    QJsonObject targets;
    int duration=340;
    bool bottom=true;

    void observe(EffectWindow *w) {
        connect(w,&EffectWindow::minimizedChanged,this,&LarkGenie::change,Qt::UniqueConnection);
    }
    void change(EffectWindow *w) {
        if (effects->isScreenLocked() || effects->activeFullScreenEffect() || !w->isNormalWindow()
            || w->isFullScreen() || w->frameGeometry().isEmpty() || !animationTime(Ms(duration))) return;
        if (!flights.contains(w)) {
            QRectF target=w->iconGeometry();
            const auto a=targets.value(w->internalId().toString()).toArray();
            if (a.size()==4 && a[2].toDouble()>0 && a[3].toDouble()>0)
                target=QRectF(a[0].toDouble(),a[1].toDouble(),a[2].toDouble(),a[3].toDouble());
            if (target.isEmpty()) {
                const auto screen=effects->clientArea(FullScreenArea,w);
                target=QRectF(screen.center().x()-12,screen.bottom()-24,24,24);
            }
            Flight f;
            f.ref=EffectWindowVisibleRef(w,EffectWindow::PAINT_DISABLED_BY_MINIMIZE);
            f.target=target;
            f.side=a.size()==4 ? !bottom : target.right()<w->frameGeometry().left();
            f.phase=w->isMinimized()?0.:1.;
            flights.insert(w,f);
            redirect(w);
        }
        qCDebug(genieLog) << "flight" << w->isMinimized() << flights[w].phase << flights[w].target;
        flights[w].hiding=w->isMinimized();
        effects->addRepaintFull();
    }
public:
    LarkGenie() {
        for (auto w:effects->stackingOrder()) observe(w);
        connect(effects,&EffectsHandler::windowAdded,this,&LarkGenie::observe);
        connect(effects,&EffectsHandler::windowDeleted,this,[this](EffectWindow *w){flights.remove(w);});
        connect(effects,&EffectsHandler::screenLockingChanged,this,[this](bool locked){
            if (!locked) return;
            for (auto w:flights.keys()) unredirect(w);
            flights.clear();
        });
        QDBusConnection::sessionBus().connect("org.driftlark.Desktop","/org/driftlark/Desktop",
            "org.driftlark.Desktop","Targets",this,SLOT(setTargets(QString)));
    }
    bool isActive() const override { return !flights.isEmpty() && !effects->isScreenLocked(); }
    void prePaintScreen(ScreenPrePaintData &data,Ms now) override {
        for (auto &f:flights) {
            if (f.last.count()) {
                double delta=std::max<qint64>(0,(now-f.last).count())/std::max(1.,animationTime(Ms(duration)));
                f.phase=std::clamp(f.phase+(f.hiding?delta:-delta),0.,1.);
            }
            f.last=now;
        }
        data.mask|=PAINT_SCREEN_WITH_TRANSFORMED_WINDOWS;
        effects->prePaintScreen(data,now);
    }
    void prePaintWindow(EffectWindow *w,WindowPrePaintData &data,Ms now) override {
        if (flights.contains(w)) data.setTransformed();
        effects->prePaintWindow(w,data,now);
    }
    void apply(EffectWindow *w,int,WindowPaintData &,WindowQuadList &mesh) override {
        auto it=flights.constFind(w);
        if (it==flights.cend()) return;
        const auto &f=*it;
        const auto rect=w->frameGeometry();
        const auto dest=f.target;
        if (rect.isEmpty()) return;
        const bool left=f.side;
        const double t=f.phase*f.phase*(3.-2.*f.phase);
        mesh=mesh.makeGrid(24);
        qCDebug(genieLog) << "mesh" << mesh.size() << t;
        for (auto &quad:mesh) for (int i=0;i<4;i++) {
            auto &v=quad[i];
            const double x=v.x()/rect.width(), y=v.y()/rect.height();
            // The leading edge bends toward the dock before the trailing edge.
            // Keep the axial mapping monotone and pinch only the cross axis.
            const double near=std::clamp(left?1.-x:y,0.,1.);
            const double bend=t*(1.-t)*near*near;
            const double across=t+0.96*bend;
            const double along=t;
            v.setX(std::lerp(v.x(),dest.x()-rect.x()+x*dest.width(),left?along:across));
            v.setY(std::lerp(v.y(),dest.y()-rect.y()+y*dest.height(),left?across:along));
        }
    }
    void postPaintScreen() override {
        effects->postPaintScreen();
        for (auto it=flights.begin();it!=flights.end();) {
            if (it->phase==(it->hiding?1.:0.)) {
                unredirect(it.key());
                it=flights.erase(it);
            } else ++it;
        }
        effects->addRepaintFull();
    }
private Q_SLOTS:
    void setTargets(const QString &payload) {
        if (payload.size()>131072) return;
        auto data=QJsonDocument::fromJson(payload.toUtf8()).object();
        duration=std::clamp(data.value("duration").toInt(340),140,700);
        bottom=data.value("bottom").toBool(true);
        targets=data.value("windows").toObject();
    }
};
KWIN_EFFECT_FACTORY_SUPPORTED(LarkGenie,"metadata.json",return effects->isOpenGLCompositing();)
}
#include "genie.moc"
