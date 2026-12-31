import QtQuick
import QtTest
import MarathonOS.Shell
import MarathonOS.RealStatus as Real

TestCase {
    name: "StatusClock"

    function cleanup() {
        Display.nightshade = false;
        Display.sleepScreen = false;
        Display.screenOn = true;
    }

    function test_blankAndWake() {
        const store = Real.SystemStatusStore;
        verify(store.clock.running);
        Display.screenOn = false;
        verify(!store.clock.running);
        store.currentTime = new Date(0);
        const wake = Date.now();
        Display.screenOn = true;
        verify(store.clock.running);
        verify(store.currentTime.getTime() >= wake);
        compare(store.clock.interval, 60005 - store.currentTime.getSeconds() * 1000 - store.currentTime.getMilliseconds());
    }

    function test_visibleClocksKeepTicking() {
        Display.screenOn = false;
        Display.sleepScreen = true;
        verify(Real.SystemStatusStore.clock.running);
        Display.sleepScreen = false;
        verify(!Real.SystemStatusStore.clock.running);
        Display.nightshade = true;
        verify(Real.SystemStatusStore.clock.running);
    }
}
