import SwiftUI
import AppKit

struct LaneState: Codable {
    var active = false
    var state = "Arrêté"
}
struct Snapshot: Codable {
    var health = "", error = ""
    var sources = [String:String](), cameras = [String:String]()
    var screens = [String](), interfaces = [String]()
    var ndi = [String]()
    var ndiReady = false
    var lanes = [LaneState(), LaneState(), LaneState()]
}

final class Remote: ObservableObject {
    @Published var snapshot = Snapshot()
    @Published var status = "Connexion en cours…"
    @Published var connected = false
    private var child: Process?
    private var output: FileHandle?
    private var timer: Timer?
    private var cache = Data()

    func start(_ args: [String]) {
        guard args.count == 2 else { status = "Ouvrir la régie avec Regie.command pour joindre un Pi"; return }
        let proc = Process(), input = Pipe(), result = Pipe()
        proc.executableURL = URL(fileURLWithPath:"/usr/bin/ssh")
        proc.arguments = ["-S",args[0],"-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",args[1],
                          "cd ~/Arborescence && bash pi/remote.sh"]
        proc.standardInput = input
        proc.standardOutput = result
        output = input.fileHandleForWriting
        result.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let bytes = handle.availableData
            if bytes.isEmpty { handle.readabilityHandler = nil; return }
            DispatchQueue.main.async { self?.receive(bytes) }
        }
        proc.terminationHandler = { [weak self] _ in
            DispatchQueue.main.async {
                self?.connected = false
                self?.status = "Pi déconnecté · relancer la connexion SSH"
                self?.timer?.invalidate()
            }
        }
        do {
            try proc.run()
            child = proc
            timer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in
                self?.send(["op":"status"])
            }
            send(["op":"status"])
        } catch { status = error.localizedDescription }
    }

    private func receive(_ data: Data) {
        cache.append(data)
        while let end = cache.firstIndex(of:10) {
            let line = Data(cache[..<end])
            cache.removeSubrange(...end)
            guard let s = try? JSONDecoder().decode(Snapshot.self,from:line), s.lanes.count == 3 else { continue }
            snapshot = s
            connected = true
            status = s.error.isEmpty ? s.health : s.error
        }
    }

    func send(_ args:[String:Any]) {
        guard child?.isRunning == true, var data = try? JSONSerialization.data(withJSONObject:args) else { return }
        data.append(10)
        do { try output?.write(contentsOf:data) } catch { status = error.localizedDescription }
    }
    func stop() {
        timer?.invalidate()
        send(["op":"quit"])
        try? output?.close()
    }
}

struct Row: View {
    @ObservedObject var pi: Remote
    let lane: Int
    @State private var proto = "OMT"
    @State private var address = ""
    @State private var screen: Int = 0
    @State private var full = false
    @State private var sync = false
    var body: some View {
        let state = pi.snapshot.lanes[lane-1]
        let sources = proto == "OMT" ? pi.snapshot.sources : Dictionary(pi.snapshot.ndi.map { ($0,$0) }, uniquingKeysWith: { first,_ in first })
        GroupBox {
            VStack(alignment:.leading, spacing:10) {
                HStack {
                    Label("RECEIVE  \(lane)", systemImage:"display").font(.headline)
                    Spacer()
                    Text(state.state).foregroundStyle(.secondary)
                }
                HStack {
                    HStack {
                        Picker("Protocole", selection:$proto) {
                            Text("OMT").tag("OMT")
                            Text("NDI").tag("NDI")
                        }.labelsHidden().frame(width:82)
                            .onChange(of:proto) { _,_ in address = ""; sync = false }
                        TextField(proto == "OMT" ? "Adresse:port" : "Nom NDI complet",text:$address).frame(minWidth:165)
                        Menu("Sources") {
                            ForEach(sources.keys.sorted(),id:\.self) { key in
                                Button(sources[key] ?? key) { address = key }
                            }
                        }.frame(width:110)
                        Picker("Écran",selection:$screen) {
                            if pi.snapshot.screens.isEmpty { Text("Absent").tag(0) }
                            ForEach(pi.snapshot.screens.indices,id:\.self) { i in
                                Text(pi.snapshot.screens[i]).tag(i)
                            }
                        }.frame(width:155)
                        Toggle("Plein écran",isOn:$full)
                    }.disabled(state.active)
                    Spacer()
                    Button(state.active ? "Arrêter" : "Recevoir") {
                        if state.active { pi.send(["op":"stop","lane":lane]) }
                        else { pi.send(["op":"receive","lane":lane,"screen":screen,"full":full,"address":address,"sync":sync,"protocol":proto]) }
                    }.disabled(!state.active && (address.isEmpty || !pi.snapshot.screens.indices.contains(screen)))
                    .buttonStyle(.borderedProminent).tint(state.active ? .red : .teal)
                }
                Toggle("Suivre l’horloge Arborescence · 4 images",isOn:$sync).disabled(state.active || proto == "NDI")
            }.padding(9)
        }
        .onChange(of: pi.snapshot.screens) { _,list in
            if !state.active && !list.isEmpty { screen = min(lane-1,list.count-1) }
        }
    }
}

struct SendPanel: View {
    @ObservedObject var pi: Remote
    @State private var proto = "OMT"
    @State var camera = ""
    @State var ip = ""
    @State var height = 1080
    @State var rate = 30
    var body: some View {
        let state = pi.snapshot.lanes[2]
        GroupBox {
            VStack(alignment:.leading,spacing:10) {
                HStack {
                    Label("SEND  ·  Caméra",systemImage:"video").font(.headline)
                    Spacer()
                    Text(state.state).foregroundStyle(.secondary)
                }
                HStack {
                    HStack {
                        Picker("Protocole", selection:$proto) {
                            Text("OMT").tag("OMT")
                            Text("NDI").tag("NDI")
                        }.labelsHidden().frame(width:82)
                        Picker("Caméra",selection:$camera) {
                            Text("Choisir…").tag("")
                            ForEach(pi.snapshot.cameras.keys.sorted(),id:\.self) { k in
                                Text(pi.snapshot.cameras[k] ?? k).tag(k)
                            }
                        }.labelsHidden().frame(minWidth:170)
                        Picker("Interface",selection:$ip) {
                            Text("Interface…").tag("")
                            ForEach(pi.snapshot.interfaces,id:\.self) { Text($0).tag($0) }
                        }.labelsHidden().frame(width:155).disabled(proto == "NDI")
                        Picker("Format",selection:$height) {
                            ForEach([480,720,1080,2160],id:\.self) { Text("\(String($0))p").tag($0) }
                        }.labelsHidden().frame(width:100)
                            .onChange(of:height) { _, h in if h == 2160 && rate > 30 { rate = 30 } }
                        Picker("Cadence",selection:$rate) {
                            ForEach(height == 2160 ? [24,25,30] : [24,25,30,50,60],id:\.self) { Text("\($0) i/s").tag($0) }
                        }.labelsHidden().frame(width:106)
                    }.disabled(state.active)
                    Spacer()
                    Button(state.active ? "Arrêter" : "Émettre") {
                        if state.active { pi.send(["op":"stop","lane":3]) }
                        else { pi.send(["op":"send","camera":camera,"ip":ip,"height":height,"fps":rate,"protocol":proto]) }
                    }.buttonStyle(.borderedProminent).tint(state.active ? .red : .teal)
                        .disabled(!state.active && (camera.isEmpty || (proto == "OMT" ? ip.isEmpty : !pi.snapshot.ndiReady)))
                }
                Text(proto == "NDI" ? "NDI · Interfaces automatiques. Tout récepteur ayant accès à la source peut voir la caméra." : "TCP 6510 · Sur le réseau sélectionné, tout récepteur capable de s’abonner peut voir la caméra.")
                    .foregroundStyle(.secondary).font(.caption)
            }.padding(9)
        }
    }
}

struct Dashboard: View {
    @ObservedObject var pi: Remote
    var body: some View {
        VStack(alignment:.leading,spacing:13) {
            HStack {
                Label("Arborescence",systemImage:"point.3.connected.trianglepath.dotted").font(.title.bold())
                Spacer()
                Text(pi.status).foregroundStyle(.secondary)
                Button("Actualiser",systemImage:"arrow.clockwise") { pi.send(["op":"refresh"]) }.disabled(!pi.connected)
            }
            Text("Raspberry Pi   /   \(pi.snapshot.screens.count) écran(s)   /   \(pi.snapshot.sources.count) source(s) OMT   /   \(pi.snapshot.ndiReady ? "\(pi.snapshot.ndi.count) source(s) NDI" : "NDI indisponible")")
                .foregroundStyle(.secondary)
            Row(pi:pi,lane:1)
            Row(pi:pi,lane:2)
            SendPanel(pi:pi)
            Text("Fermer cette régie arrête ses sorties et son émetteur sur le Pi.").font(.caption).foregroundStyle(.secondary)
        }.padding(22).frame(minWidth:950).background(Color(nsColor:.windowBackgroundColor)).disabled(!pi.connected)
    }
}

final class Delegate:NSObject,NSApplicationDelegate,NSWindowDelegate {
    let pi = Remote()
    var window:NSWindow!
    func applicationDidFinishLaunching(_ notification:Notification) {
        window = NSWindow(contentViewController:NSHostingController(rootView:Dashboard(pi:pi)))
        window.styleMask = [.closable,.titled,.miniaturizable,.resizable]
        window.title="Arborescence · Régie"
        window.center()
        window.delegate=self
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        if CommandLine.arguments.count == 3 && CommandLine.arguments[1] == "--snapshot" {
            pi.snapshot = Snapshot(health:"Test", screens:["HDMI-A-1", "HDMI-A-2"],
                                   interfaces:["192.0.2.7"])
            pi.status = "Simulation · 45 °C · 1500 MHz"
            pi.connected = true
            DispatchQueue.main.asyncAfter(deadline:.now()+0.7) {
                guard let view=self.window.contentView,
                    let rep=view.bitmapImageRepForCachingDisplay(in:view.bounds) else { exit(2) }
                view.cacheDisplay(in:view.bounds,to:rep)
                do {
                    try rep.representation(using:.png,properties:[:])?.write(
                        to:URL(fileURLWithPath:CommandLine.arguments[2]))
                } catch { exit(3) }
                NSApp.terminate(nil)
            }
        } else {
            pi.start(Array(CommandLine.arguments.dropFirst()))
        }
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool { true }
    func applicationWillTerminate(_ notification:Notification) { pi.stop() }
}
signal(SIGPIPE,SIG_IGN)
let app=NSApplication.shared
let delegate=Delegate()
app.delegate=delegate
app.setActivationPolicy(.regular)
app.run()
