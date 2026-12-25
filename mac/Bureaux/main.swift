import AppKit
import SwiftUI
import Darwin

// This utility does not start or communicate with a video station.
struct Client: Decodable, Identifiable {
    let id, name, user, host:String
    let port:Int
    let viewer:String?
    static let folder=FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/Bureaux LAN")
    var valid:Bool {
        id.range(of:"^[0-9a-f]{32}$",options:.regularExpression) != nil &&
        user.range(of:"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}$",options:.regularExpression) != nil &&
        host.range(of:"^[a-zA-Z0-9][a-zA-Z0-9-]{0,62}[.]local$",options:.regularExpression) != nil &&
        (1024...65535).contains(port) && [nil,"apple","realvnc"].contains(viewer)
    }
    var key:String {FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".ssh/bureau-"+id).path}
    var arguments:[String] {
        ["-4","-F","/dev/null","-N","-T","-i",key,"-o","IdentitiesOnly=yes","-o","BatchMode=yes",
         "-o","StrictHostKeyChecking=yes","-o","HostKeyAlias=bureau-"+id,
         "-o","UserKnownHostsFile=\""+key+".host\"","-o","GlobalKnownHostsFile=/dev/null",
         "-o","UpdateHostKeys=no","-o","ForwardAgent=no","-o","ConnectTimeout=35",
         "-o","ExitOnForwardFailure=yes","-o","ServerAliveInterval=10","-o","ServerAliveCountMax=2",
         "-L","127.0.0.1:\(port):127.0.0.1:5998",user+"@"+host]
    }
    static func load()->[Client] {
        guard let data=try? Data(contentsOf:folder.appendingPathComponent("clients.json")),
              let list=try? JSONDecoder().decode([Client].self,from:data),
              Set(list.map(\.port)).count==list.count,Set(list.map(\.id)).count==list.count else{return []}
        return list.filter(\.valid)
    }
}
final class Bureau:ObservableObject, Identifiable {
    let client:Client
    var id:String {client.id}
    @Published var state="Disponible"
    @Published var active=false
    @Published var busy=false
    private var ssh:Process?
    init(_ c:Client) {client=c}
    func stop(_ message:String="Déconnecté") {
        let p=ssh
        ssh=nil;active=false;busy=false;state=message
        if let p,p.isRunning {p.terminate()}
    }
    private func viewer() {
        if client.viewer=="realvnc" {
            guard let app=NSWorkspace.shared.urlForApplication(withBundleIdentifier:"com.realvnc.vncviewer")
            else {stop("VNC Viewer indisponible");return}
            let launch=NSWorkspace.OpenConfiguration()
            launch.arguments=["127.0.0.1::\(client.port)"]
            launch.createsNewApplicationInstance=true
            NSWorkspace.shared.openApplication(at:app,configuration:launch) { _,err in
                if err != nil {DispatchQueue.main.async {self.stop("Impossible d’ouvrir VNC Viewer")}}
            }
            return
        }
        guard let url=URL(string:"vnc://127.0.0.1:\(client.port)"),
              let app=NSWorkspace.shared.urlForApplication(withBundleIdentifier:"com.apple.ScreenSharing")
        else {stop("Partage d’écran indisponible");return}
        NSWorkspace.shared.open([url],withApplicationAt:app,configuration:NSWorkspace.OpenConfiguration()) { _,err in
            if err != nil {DispatchQueue.main.async {self.stop("Partage d’écran indisponible")}}
        }
    }
    func start() {
        guard !busy else{return}
        if active,ssh?.isRunning==true {viewer();return}
        let p=Process()
        p.executableURL=URL(fileURLWithPath:"/usr/bin/ssh")
        p.arguments=client.arguments
        p.standardInput=FileHandle.nullDevice
        p.standardOutput=FileHandle.nullDevice
        let err=Pipe()
        p.standardError=err
        ssh=p;busy=true;state="Connexion SSH…"
        p.terminationHandler={ [weak self] done in
            let text=String(decoding:err.fileHandleForReading.readDataToEndOfFile().suffix(512),as:UTF8.self)
            DispatchQueue.main.async {
                guard let self,self.ssh===done else{return}
                let detail=text.split(separator:"\n").last(where:{$0.hasPrefix("ssh:") || $0.hasPrefix("bind ")})
                self.stop(text.contains("Host key verification") ? "Identité SSH à vérifier" :
                         text.contains("Address already in use") ? "Port local occupé" :
                         text.contains("Permission denied") ? "Clé SSH refusée" :
                         text.contains("No route to host") ? "Vérifier Réseau local dans les réglages de confidentialité" :
                         detail.map(String.init) ?? "Connexion SSH interrompue (\(done.terminationStatus))")
            }
        }
        do {try p.run()} catch {stop("SSH indisponible");return}
        // Wait for this SSH process to own the loopback listener. Do not send
        // the viewer to a pre-existing process on the same local port.
        waitForListener(p,remaining:100)
    }
    private func waitForListener(_ p:Process,remaining:Int) {
        guard ssh===p,p.isRunning else{return}
        guard remaining>0 else {stop("Délai de connexion dépassé");return}
        let check=Process()
        check.executableURL=URL(fileURLWithPath:"/usr/sbin/lsof")
        check.arguments=["-nP","-a","-p",String(p.processIdentifier),"-iTCP@127.0.0.1:"+String(client.port),"-sTCP:LISTEN"]
        check.standardOutput=FileHandle.nullDevice
        check.standardError=FileHandle.nullDevice
        check.terminationHandler={ [weak self] result in
            DispatchQueue.main.asyncAfter(deadline:.now()+(remaining>95 ? 0.2:0.5)) {
                guard let self,self.ssh===p,p.isRunning else{return}
                if result.terminationStatus==0 {
                    self.busy=false;self.active=true;self.state="Tunnel SSH ouvert";self.viewer()
                } else {self.waitForListener(p,remaining:remaining-1)}
            }
        }
        do {try check.run()} catch {stop("Vérification SSH impossible")}
    }
}
struct Row:View {
    @ObservedObject var desk:Bureau
    var body:some View {
        HStack(spacing:16) {
            Image(systemName:"desktopcomputer").font(.title).foregroundStyle(desk.active ? Color.green : Color.secondary)
            VStack(alignment:.leading,spacing:4) {
                Text(desk.client.name).font(.headline)
                Text(desk.client.host+" · "+(desk.client.viewer=="realvnc" ? "VNC Viewer":"Partage d’écran")).foregroundStyle(.secondary)
                Text(desk.state).font(.callout)
            }
            Spacer()
            if desk.active || desk.busy {Button("Fermer le tunnel"){desk.stop()}}
            Button("Voir l’écran"){desk.start()}.disabled(desk.busy).buttonStyle(.borderedProminent)
        }.padding(16).background(.background,in:RoundedRectangle(cornerRadius:12))
    }
}
struct Panel:View {
    let desks:[Bureau]
    var body:some View {
        VStack(alignment:.leading,spacing:14) {
            Label("Bureaux LAN",systemImage:"lock.shield").font(.title.bold())
            if desks.isEmpty {Text("Aucun bureau configuré.")}
            ForEach(desks){Row(desk:$0)}
            Text("Quitter Bureaux LAN ferme les tunnels SSH et les connexions aux bureaux.").font(.callout).foregroundStyle(.secondary)
        }.padding(22).frame(width:615)
    }
}
final class Delegate:NSObject,NSApplicationDelegate {
    let desks=Client.load().map(Bureau.init)
    var window:NSWindow!
    var pending:String?
    func applicationDidFinishLaunching(_ note:Notification) {
        let menu=NSMenu(),file=NSMenu()
        let head=menu.addItem(withTitle:"Bureaux LAN",action:nil,keyEquivalent:"")
        head.submenu=file
        file.addItem(withTitle:"Quitter Bureaux LAN",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        NSApp.mainMenu=menu
        window=NSWindow(contentViewController:NSHostingController(rootView:Panel(desks:desks)))
        window.styleMask=[.titled,.closable,.miniaturizable]
        window.title="Bureaux LAN"
        window.center();window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        if let pending {desks.first{$0.id==pending}?.start()}
    }
    func application(_ application:NSApplication, open urls:[URL]) {
        guard let url=urls.first,url.isFileURL,
              let desk=desks.first(where:{Client.folder.appendingPathComponent($0.id+".bureau").path==url.path}) else{return}
        if window==nil {pending=desk.id} else {window.makeKeyAndOrderFront(nil);desk.start()}
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool {true}
    func applicationWillTerminate(_ note:Notification){desks.forEach{$0.stop()}}
}
let app=NSApplication.shared
let delegate=Delegate()
app.delegate=delegate
app.setActivationPolicy(.regular)
app.run()
