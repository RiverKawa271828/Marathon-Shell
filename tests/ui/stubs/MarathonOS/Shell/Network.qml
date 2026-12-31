pragma Singleton
import QtQml

QtObject {
    property bool wifiEnabled: false
    property int wifiSignalStrength: 0
    property bool ethernetConnected: false
    property bool airplaneModeEnabled: false
    property int cancelledConnects: 0
    property bool wifiAvailable: true
    property bool hotspotSupported: wifiAvailable
    property var availableNetworks: []
    property bool wifiConnected: false
    property string connectivity: "full"
    property string wifiSsid: ""
    signal connectionSuccess
    signal connectionFailed(string message)
    function cancelPendingConnection() {
        cancelledConnects++;
    }
    property int scanCount: 0
    function scanWifi() {
        scanCount++;
    }
    function connectToNetwork(ssid, password) {
    }
}
