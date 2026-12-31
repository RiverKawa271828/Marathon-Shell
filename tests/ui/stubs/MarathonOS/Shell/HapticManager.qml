pragma Singleton
import QtQml

QtObject {
    property var played: []
    property bool available: false
    function pinDigit() {
        played = played.concat(["pinDigit"]);
    }
    function light() {
        played = played.concat(["light"]);
    }
    function pilotActivation() {
        navigation();
    }
    function navigation() {
        played = played.concat(["navigation"]);
    }
    function unlockFeedback(fingerprint) {
        played = played.concat([fingerprint ? "heavy" : "medium"]);
    }
    function medium() {
        played = played.concat(["medium"]);
    }
    property bool hasMismatch: false
    function fingerprintMismatch() {
        if (hasMismatch)
            played = played.concat(["31003"]);
        return hasMismatch;
    }
    function heavy() {
        played = played.concat(["heavy"]);
    }
    function tick() {
        played = played.concat(["tick"]);
    }
    function vibrate() {
    }
    function cancelVibration() {
    }
    function vibratePattern() {
    }
}
