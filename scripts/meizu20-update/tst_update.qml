import QtQuick
import QtTest

TestCase {
    name: "ToolboxUpdate"
    width: 360
    height: 720
    visible: true
    when: windowShown
    QtObject {
        id: selfCheck
        property bool busy: false
        property bool authorizationFailed: false
        property var report: ({})
    }
    QtObject {
        id: localUpdate
        property bool busy: false
        property string state: ""
        property string message: ""
        property string folder: ""
        property var systemInfo: ({"IMAGE_VERSION":"26122802","meizu20-tools":"0.2.0-r65","model":"Meizu 20"})
    }
    SelfCheckView { id: page; anchors.fill: parent; zh: true }
    function test_colors() {
        page.zh = true
        compare(page.info.IMAGE_VERSION,"26122802")
        compare(page.pageTitle,"系统升级与自检")
        compare(page.statusColor("pass"),"#4ade80")
        compare(page.statusColor("unknown"),"#facc15")
        compare(page.statusColor("fail"),"#f87171")
        compare(page.statusColor("skip"),"#a1a1aa")
        selfCheck.report = {state:"fail", rows:["pass","unknown","fail","skip"].map((status,i) =>
            ({name:"检查项",status:status,group:i,reason:"",expected:"",actual:""}))}
        wait(80)
        compare(page.count("pass"),1)
        verify(page.contentHeight > page.height)
    }
    function test_actions() {
        verify(page.ready)
        for (let [phase, action] of [["toolbox","toolbox-update"],["resume","resume"],["checked","upgrade"], ["prepared","install"],
                ["installed","rollback"], ["restored","install"], ["pending","cancel"], ["trial-checked","trial-stage"], ["trial-base","trial-enable"], ["trial-running","trial-confirm"]]) {
            localUpdate.state = phase
            compare(page.nextAction, action)
            verify(page.operationLabel(action).length > 0)
        }
        localUpdate.busy = true
        verify(page.updating)
        localUpdate.busy = false
        page.zh = false
        compare(page.operationLabel("cancel"), "Cancel scheduled action")
    }
}
