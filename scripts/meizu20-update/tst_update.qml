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
        property var systemInfo: ({"IMAGE_VERSION":"26122802","meizu20-tools":"0.2.0-r66","model":"Meizu 20"})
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
    function test_resumeAndReport() {
        page.zh = true
        localUpdate.folder = "/home/user/Downloads/private"
        localUpdate.state = "resume"
        verify(findChild(page, "resumePanel").visible)
        localUpdate.state = "checked"
        verify(!findChild(page, "resumePanel").visible)
        selfCheck.report = {date:"2026-12-29", rows:["pass","unknown","fail","skip"].map((status,i) =>
            ({name:"item"+i,status:status,group:i,reason:"",expected:"",actual:""}))}
        compare(page.issueCount, 2)
        findChild(page, "issueFilter").clicked()
        compare(page.shownRows.map(r => r.status).join(","), "unknown,fail")
        const report = page.summary()
        verify(report.includes("26122802") && report.includes("0.2.0-r66"))
        verify(report.includes("item0") && report.includes("item3"))
        verify(!report.includes(localUpdate.folder))
        selfCheck.report = {rows:[{name:"ok",status:"pass",group:0,reason:"",actual:"",expected:""}]}
        verify(!page.issuesOnly)
        compare(page.shownRows.length, 1)
        verify(!findChild(page, "issueFilter").visible)
    }
    function test_actions() {
        verify(page.ready)
        for (let [phase, action] of [["toolbox","toolbox-update"],["resume","resume"],["checked","upgrade"], ["prepared","install"],
                ["installed","rollback"], ["restored","install"], ["pending","cancel"], ["kernel-checked","kernel-upgrade"], ["trial-base","kernel-resume"], ["trial-running","trial-confirm"]]) {
            localUpdate.state = phase
            compare(page.nextAction, action)
            verify(page.operationLabel(action).length > 0)
        }
        localUpdate.state = "kernel-checked"
        verify(findChild(page, "deleteIncomplete").visible)
        compare(findChild(page, "deleteIncomplete").text, "取消并清理预检缓存")
        localUpdate.state = "trial-incomplete"
        verify(findChild(page, "deleteIncomplete").visible)
        localUpdate.state = "trial-active"
        verify(findChild(page, "chooseUpdate").visible)
        verify(!findChild(page, "deleteIncomplete").visible)
        localUpdate.busy = true
        verify(page.updating)
        localUpdate.busy = false
        page.zh = false
        compare(page.operationLabel("cancel"), "Cancel scheduled action")
    }
}
