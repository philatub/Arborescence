import SwiftUI
import AppKit

final class Delegate:NSObject,NSApplicationDelegate {
    let fleet=Fleet()
    let monitor=Monitor()
    var measuring=false
    var window:NSWindow!
    func applicationDidFinishLaunching(_ notification:Notification) {
        let menu=NSMenu()
        func submenu(_ title:String)->NSMenu {
            let item=menu.addItem(withTitle:title,action:nil,keyEquivalent:"")
            let sub=NSMenu(title:title);item.submenu=sub;return sub
        }
        let app=submenu("Arborescence")
        app.addItem(withTitle:"À propos d’Arborescence",action:#selector(NSApplication.orderFrontStandardAboutPanel(_:)),keyEquivalent:"")
        app.addItem(.separator())
        app.addItem(withTitle:"Masquer Arborescence",action:#selector(NSApplication.hide(_:)),keyEquivalent:"h")
        app.addItem(withTitle:"Quitter Arborescence",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let edit=submenu("Édition")
        for (title,action,key) in [("Annuler","undo:","z"),("Couper","cut:","x"),("Copier","copy:","c"),("Coller","paste:","v"),("Tout sélectionner","selectAll:","a")] {
            edit.addItem(withTitle:title,action:Selector(action),keyEquivalent:key)
        }
        let win=submenu("Fenêtre")
        win.addItem(withTitle:"Réduire",action:#selector(NSWindow.performMiniaturize(_:)),keyEquivalent:"m")
        win.addItem(withTitle:"Fermer",action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w")
        NSApp.windowsMenu=win;NSApp.mainMenu=menu
        let args=Array(CommandLine.arguments.dropFirst())
        measuring=args.first=="--measure-pair"
        if measuring {fleet.page="multiview"} else {fleet.start(args)}
        window=NSWindow(contentViewController:NSHostingController(rootView:Dashboard(monitor:monitor).environmentObject(fleet)))
        window.styleMask=[.titled,.resizable,.closable,.miniaturizable]
        window.title="Arborescence"
        window.setContentSize(NSSize(width:1170,height:775))
        window.center()
        if !measuring {window.setFrameAutosaveName("Arborescence.main")}
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        if measuring {monitor.measure(args)}
    }
    func applicationDidBecomeActive(_ notification:Notification){if !measuring {fleet.bonjour.restart()}}
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool {true}
    func applicationWillTerminate(_ notification:Notification){monitor.stop(); if !measuring {fleet.quit()}}
}
signal(SIGPIPE,SIG_IGN)
let app=NSApplication.shared
let delegate=Delegate()
app.delegate=delegate
app.setActivationPolicy(.regular)
app.run()
