import SwiftUI
#if os(macOS)
import AppKit
#endif
import Combine
import Darwin
import CryptoKit
import Network

struct CaptureMode: Decodable, Equatable, Identifiable {
    let width,height:Int
    let format:String
    let rates:[Double]
    var id:String { "\(width) × \(height)" + (format.isEmpty ? "" : " · "+format.uppercased()) }
    static let legacy=[(1920,1080),(1280,720),(640,480),(3840,2160)].map {
        CaptureMode(width:$0.0,height:$0.1,format:"",rates:$0.1==2160 ? [24,25,30] : [24,25,30,50,60])
    }
}
struct CaptureControl: Decodable, Identifiable, Equatable {
    let key,label:String
    let min,max,step,value:Double
    var choices:[String:String]?
    var mode:String?
    var manual:Double?
    var id:String { key }
}
struct CameraCaps: Decodable, Equatable {
    let modes:[CaptureMode]
    let controls:[CaptureControl]
    let note:String
    var profiles:[CaptureMode] { modes.isEmpty ? CaptureMode.legacy : modes }
    func match(_ p:Patch) -> CaptureMode? {
        let options=profiles.filter { $0.height==p.height && $0.width==p.captureWidth &&
            (p.format==nil || p.format==$0.format) }
        return options.first(where:{$0.rates.contains(p.fps)}) ?? options.first
    }
    func validate(_ p:Patch) -> Bool {
        guard match(p)?.rates.contains(p.fps)==true else{return false}
        return (p.settings ?? [:]).allSatisfy { key,value in
            guard let c=controls.first(where:{$0.key==key}),value>=c.min,value<=c.max else{return false}
            return key != "ExposureTime" || value<=1_000_000/p.fps
        }
    }
}

struct WireRoute: Decodable {
    var transform:String?
    var vulkan:Bool?
    var tcpMode:String?
    var address, display, camera, ip: String?
    var full, sync: Bool?
    var height, width, latency: Int?
    var fps:Double?
    var format:String?
    var settings:[String:Double]?
    var quality,sampling:String?
    var threads:Int?
    var preview:Bool?
    var `protocol`: String?
}
struct LaneState: Decodable {
    var renderer,gpu:String?
    var vulkanFallback:Bool?
    var engineLabel:String {
        (renderer ?? "En attente") + (vulkanFallback == true ? " · repli Auto" : "")
    }
    var active=false
    var state="Arrêté"
    var route: WireRoute?
    var frames, dropped: Int?
    var queueMs,queueP95:Double?
    var queueTarget:Int?
}
struct TCPStats: Decodable {
    let bytesOut, bytesRetrans, timeoutEpisodes, fastRetrans, rttUs:Int
    var retransmittedPercent:Double? {
        bytesOut>0 ? 100*Double(bytesRetrans)/Double(bytesOut) : nil
    }
}
struct CaptureProcessing: Decodable {
    let gpu,mode:String
    let meanMs:Double
    let mappedInput:Bool
}
struct VideoStats: Decodable {
    var processing:CaptureProcessing?
    let tcp:TCPStats?
    let tcpMode:String?
    let fps,lossPct,sendMs:Double
    let frames,lost:Int
    let estimated:Bool
    let sampling:String
    let mbps,ratio,target,encodeMs:Double?
    let threads:Int?
    let quality:String?
}
struct Snapshot: Decodable {
    var cameraVulkan:Bool?
    var vulkanAvailable:Bool?
    var tcpPacing:Bool?
    var tcpAdaptive:Bool?
    var videoOptions:Bool?
    var adaptivePlayout:Bool?
    var transport:TransportStats?
    var videoStats:VideoStats?
    var health="", error=""
    var sources=[String:String](), cameras=[String:String]()
    var screens=[String](), interfaces=[String](), ndi=[String]()
    var ndiReady=false
    var lanes=[LaneState(), LaneState(), LaneState()]
    var uid,hostname,version,notice:String?
    var cpu,rx,tx:Double?
    var phase:[String:Double]?
    var modes:[String:[String]]?
    var network:[String:String]?
    var confirming:Bool?
    var startup:[WireRoute]?
    var capture:[String:CameraCaps]?
    var captureResult:String?
}
struct Patch: Codable, Equatable {
    var proto="OMT", address="", display="", camera="", ip=""
    var vulkan:Bool?
    var transform:String?
    var effect:String {
        get { transform ?? "direct" }
        set { transform = newValue=="direct" ? nil : newValue }
    }
    var canProcess:Bool {
        sample=="420" && ((captureWidth==1920 && height==1080) || (captureWidth==3840 && height==2160))
    }
    var outputHeight:Int { effect=="hd" ? 1080 : height }
    var outputWidth:Int { effect=="hd" ? 1920 : captureWidth }
    func supportsCamera(_ s:Snapshot) -> Bool {
        effect=="direct" || (s.cameraVulkan==true && canProcess &&
            (effect=="mirror" || (effect=="hd" && height==2160)))
    }
    var useVulkan:Bool {
        get { vulkan == true }
        set {
            vulkan = newValue ? true : nil
            if newValue { full=true; preview=nil }
        }
    }
    func supportsRenderer(_ s:Snapshot) -> Bool {
        !useVulkan || (s.vulkanAvailable == true && full && !(proto=="NDI" && preview==true))
    }
    var full=true, sync=false
    // Nil preserves the meaning of the old OMT clock toggle in saved scenes.
    var latency:Int?
    var reserve:Int {
        get {
            if let n=latency, [0,1,2,4,6].contains(n) { return n }
            return sync && proto=="OMT" ? 4 : 0
        }
        set {
            latency=newValue
            if newValue==0 || newValue==6 {sync=false}
        }
    }
    var height=1080, fps=30.0
    var tcpMode:String?
    func supportsTCP(_ s:Snapshot) -> Bool {
        !supportsPacing || tcpMode != "adaptive" || (s.tcpPacing == true && s.tcpAdaptive == true)
    }
    var supportsPacing:Bool { proto=="OMT" && effect != "hd" && captureWidth==3840 && height==2160 && fps==15 }
    var width:Int?
    var format:String?
    var settings:[String:Double]?
    var quality,sampling:String?
    var threads:Int?
    var preview:Bool?
    var samples:[String] {
        let fmt=format?.lowercased() ?? ""
        if fmt=="uyvy-csi" {return ["422"]}
        return ["yuyv","uyvy","uyvy422","yuyv422","yuv422p","rgb24","bgr24","bgra","bgr0"].contains(fmt) ? ["420","422"] : ["420"]
    }
    var sample:String { sampling ?? samples[0] }
    var target:Double {
        let rates:[Double]
        switch outputHeight {
        case 2160...:rates=[200,300,600]
        case 1440...:rates=[120,300,450]
        case 1080...:rates=[86,200,260]
        case 720...:rates=[45,68,136]
        default:rates=[24,36,72]
        }
        return rates[quality=="LQ" ? 0 : quality=="HQ" ? 2 : 1]*1.048576*fps/60
    }
    var captureWidth:Int { width ?? [480:640,720:1280,1080:1920,2160:3840][height] ?? 0 }
    mutating func select(_ m:CaptureMode) {
        transform=nil; sampling=nil; width=m.width; height=m.height; format=m.format.isEmpty ? nil : m.format
        if !m.rates.contains(fps) {
            fps=m.rates.min(by:{abs($0-30)<abs($1-30)}) ?? 30
        }
    }
    mutating func selectCamera(_ device:String, _ caps:CameraCaps?) {
        camera=device; settings=nil; format=nil
        let profiles=caps?.profiles ?? CaptureMode.legacy
        if let m=profiles.first(where:{$0.width==captureWidth && $0.height==height && $0.rates.contains(fps)})
            ?? profiles.first(where:{$0.width==1920 && $0.height==1080 && $0.rates.contains(30)})
            ?? profiles.first { select(m) }
    }
    var title=""
    mutating func apply(_ r:WireRoute) {
        proto=r.protocol ?? "OMT"
        effect=r.transform ?? "direct"
        vulkan=r.vulkan==true ? true : nil
        address=r.address ?? ""; display=r.display ?? ""
        full=r.full ?? true; sync=r.sync ?? false; latency=r.latency
        camera=r.camera ?? ""; ip=r.ip ?? ""
        height=r.height ?? 1080; fps=r.fps ?? 30
        width=r.width;format=r.format;settings=r.settings
        quality=r.quality;sampling=r.sampling;threads=r.threads;preview=r.preview
        if supportsPacing {tcpMode=r.tcpMode}
    }
    func command(_ i:Int) -> [String:Any] {
        if i==2 {
            var packet:[String:Any]=["op":"send","lane":3,"protocol":proto,"camera":camera,"ip":ip,
                    "fps":fps,"height":height,"width":captureWidth,"format":format ?? "",
                    "settings":settings ?? [:]]
            if let transform {packet["transform"]=transform}
            if let sampling {packet["sampling"]=sampling}
            if proto=="OMT" {
                if let quality {packet["quality"]=quality}
                if let threads {packet["threads"]=threads}
                if supportsPacing, let tcpMode {packet["tcpMode"]=tcpMode}
            }
            return packet
        }
        var packet:[String:Any]=["op":"receive","lane":i+1,"protocol":proto,"address":address,
                "display":display,"full":full,"latency":reserve,"sync":proto=="OMT" && sync && reserve>0 && reserve != 6]
        if useVulkan {packet["vulkan"]=true}
        if proto=="NDI",let preview {packet["preview"]=preview}
        return packet
    }
}
struct Entry: Codable, Identifiable {
    var id=UUID()
    var name:String
    var host:String
    var user:String
    var uid=""
    var windows:Bool?
    var stationCommand:String {
        windows == true ? #"cmd.exe /d /c Arborescence\station.cmd"# : "cd ~/Arborescence && bash pi/remote.sh"
    }
    var auto=true
    var patches=[Patch(),Patch(),Patch()]
    var target:String { user+"@"+host }
    // Provisioned only after out-of-band verification of the server key.
    #if os(macOS)
    var identity:URL? {
        guard uid.range(of:"^[0-9a-f]{32}$",options:.regularExpression) != nil else{return nil}
        let file=FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".ssh/arborescence-"+uid)
        return FileManager.default.fileExists(atPath:file.path+".host") ? file : nil
    }
    mutating func adoptLANName(_ name:String?,addresses:[String]) {
        guard identity != nil,let name,addresses.contains(host),
              name.range(of:"^[a-zA-Z0-9][a-zA-Z0-9-]{0,62}$",options:.regularExpression) != nil else{return}
        host=name.lowercased()+".local"
    }
    #endif
    var valid:Bool {
        target.range(of:"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}@[A-Za-z0-9][A-Za-z0-9.-]{0,252}$",
                     options:.regularExpression) != nil && !name.trimmingCharacters(in:.whitespaces).isEmpty
    }
}
struct Found: Identifiable {
    var id:String
    var name:String
    var host:String
    var windows=false
}
final class Bonjour:NSObject, NetServiceBrowserDelegate, NetServiceDelegate {
    private var browser:NetServiceBrowser?
    private var services=[String:NetService]()
    private var monitor:NWPathMonitor?
    private var retry:DispatchWorkItem?
    private var interval=2.0
    private let type:String
    var change:((String,Found?)->Void)?
    var video:((String,Int?)->Void)?
    var failure:((String)->Void)?
    var available:(()->Void)?
    init(type:String="_arborescence._tcp.") { self.type=type; super.init() }
    func start() {
        guard monitor == nil else { return }
        let path=NWPathMonitor()
        monitor=path
        var initial=true
        path.pathUpdateHandler={ [weak self,weak path] _ in
            guard let self,let path,self.monitor === path else { return }
            if initial { initial=false; return }
            self.schedule(0.6)
        }
        path.start(queue:.main)
        search()
    }
    private func clear() {
        browser?.delegate=nil
        browser?.stop()
        browser=nil
        let previous=services
        services.removeAll()
        for (name,service) in previous {
            service.delegate=nil
            service.stop()
            change?(name,nil)
            video?(name,nil)
        }
    }
    func stop() {
        retry?.cancel();retry=nil
        monitor?.cancel();monitor=nil
        interval=2
        clear()
    }
    deinit { monitor?.cancel(); retry?.cancel(); browser?.stop() }
    func restart() {
        if monitor == nil {start()} else {search()}
    }
    private func schedule(_ delay:Double) {
        guard monitor != nil else {return}
        retry?.cancel()
        let next=DispatchWorkItem { [weak self] in self?.search() }
        retry=next
        DispatchQueue.main.asyncAfter(deadline:.now()+delay,execute:next)
    }
    private func search() {
        retry?.cancel();retry=nil
        clear()
        let b=NetServiceBrowser()
        browser=b
        b.delegate=self
        b.searchForServices(ofType:type,inDomain:"local.")
    }
    func netServiceBrowser(_ browser:NetServiceBrowser,didFind service:NetService,moreComing:Bool) {
        guard browser === self.browser else {return}
        services[service.name]?.delegate=nil
        services[service.name]?.stop()
        services[service.name]=service
        service.delegate=self
        service.resolve(withTimeout:7)
    }
    func netServiceBrowser(_ browser:NetServiceBrowser,didRemove service:NetService,moreComing:Bool) {
        guard browser === self.browser else {return}
        let old=services.removeValue(forKey:service.name)
        old?.delegate=nil; old?.stop()
        change?(service.name,nil)
        video?(service.name,nil)
    }
    func netServiceBrowser(_ browser:NetServiceBrowser,didNotSearch errorDict:[String:NSNumber]) {
        guard browser === self.browser else {return}
        failure?("Bonjour indisponible · vérifier l’accès au réseau local")
        schedule(interval);interval=min(60,interval*2)
    }
    func netServiceBrowserDidStopSearch(_ browser:NetServiceBrowser) {
        if browser === self.browser && retry == nil {schedule(2)}
    }
    func netService(_ service:NetService,didNotResolve errorDict:[String:NSNumber]) {
        guard services[service.name] === service else {return}
        DispatchQueue.main.asyncAfter(deadline:.now()+5) { [weak self,weak service] in
            guard let self, let service,self.services[service.name] === service else {return}
            service.resolve(withTimeout:7)
        }
    }
    func netServiceDidResolveAddress(_ service:NetService) {
        guard services[service.name] === service else {return}
        interval=2
        if let video {
            guard (1...65535).contains(service.port) else {return}
            available?()
            video(service.name,service.port)
            return
        }
        guard service.port==22, let data=service.txtRecordData(),
              let bytes=NetService.dictionary(fromTXTRecord:data)["id"],
              let uid=String(data:bytes,encoding:.utf8),
              uid.range(of:"^[0-9a-f]{32}$",options:.regularExpression) != nil else { return }
        var host=service.hostName?.trimmingCharacters(in:CharacterSet(charactersIn:".")) ?? ""
        for address in service.addresses ?? [] {
            let ip:String?=address.withUnsafeBytes { raw in
                guard raw.count>=MemoryLayout<sockaddr_in>.size, let base=raw.baseAddress else{return nil}
                let sa=base.assumingMemoryBound(to:sockaddr.self)
                guard sa.pointee.sa_family==AF_INET else{return nil}
                var text=[CChar](repeating:0,count:1025)
                guard getnameinfo(sa,socklen_t(raw.count),&text,socklen_t(text.count),nil,0,NI_NUMERICHOST)==0 else{return nil}
                return String(cString:text)
            }
            if let ip { host=ip; break }
        }
        guard !host.isEmpty else { return }
        let name=service.name.components(separatedBy:" · ").first ?? host
        let windows=NetService.dictionary(fromTXTRecord:data)["os"]==Data("windows".utf8)
        available?()
        change?(service.name,Found(id:uid,name:name,host:host,windows:windows))
    }
}
struct TransportStats:Decodable {
    let receivers:Int
    let skipped:Int?
    let mbps:Double?
}

private final class VideoDiscovery:ObservableObject {
    @Published var names=[String:Int]()
    @Published var errors=[String:String]()
    @Published var portState=""
    private var searches=[Bonjour]()
    private var connection:NWConnection?
    private var timer:DispatchWorkItem?
    func start() {
        stop()
        for tag in ["OMT","NDI"] {
            let b=Bonjour(type:"_"+tag.lowercased()+"._tcp.")
            b.video={ [weak self] name,port in self?.names[tag+" · "+name]=port }
            b.failure={ [weak self] error in self?.errors[tag]=error }
            b.available={ [weak self] in self?.errors[tag]=nil }
            searches.append(b);b.start()
        }
    }
    func stop() {
        for b in searches {b.stop()}
        searches.removeAll()
        names.removeAll()
        errors.removeAll()
        cancelCheck()
    }
    func cancelCheck() {
        connection?.cancel()
        connection=nil
        timer?.cancel()
        timer=nil
        portState=""
    }
    // Probe only the authenticated station, never an address supplied by an mDNS peer.
    func check(_ host:String) {
        cancelCheck()
        let c=NWConnection(host:.init(host),port:6510,using:.tcp)
        connection=c
        portState="Connexion…"

        c.stateUpdateHandler={ [weak self,weak c] state in
            guard let self,let c,self.connection === c else {return}
            switch state {
            case .ready: self.finish(c,"Accessible")
            case .failed(let reason):self.finish(c,reason.localizedDescription)
            case .waiting(.posix(.ECONNREFUSED)):self.finish(c,"Connexion refusée")
            default:break
            }
        }
        let timeout=DispatchWorkItem { [weak self,weak c] in if let c { self?.finish(c,"Délai dépassé") } }
        timer=timeout
        DispatchQueue.main.asyncAfter(deadline:.now()+5,execute:timeout)
        c.start(queue:.main)
    }
    private func finish(_ c:NWConnection,_ result:String) {
        guard connection === c else {return}
        cancelCheck()
        portState=result
    }
    deinit {connection?.cancel(); timer?.cancel()}
}

struct NetworkPanel:View {
    let host:String
    let snapshot:Snapshot
    @Environment(\.scenePhase) private var phase
    @State private var open=false
    @StateObject private var discovery=VideoDiscovery()
    private var observing:Bool {
        #if os(macOS)
        return open
        #else
        return open && phase == .active
        #endif
    }
    private var omt:Bool {
        let lane=snapshot.lanes[2]
        return lane.active && lane.route?.protocol=="OMT"
    }
    private func rate(_ n:Double?)->String {
        guard let n else {return "—"}
        return n.formatted(.number.precision(.fractionLength(0...2)))+" Mbit/s"
    }
    var body:some View {
        DisclosureGroup(isExpanded:$open) {
            VStack(alignment:.leading,spacing:12) {
                LabeledContent("SSH · TCP 22",value:"Connecté")
                LabeledContent("Trafic sortant de la station",value:rate(snapshot.tx))
                if let t=snapshot.transport {
                    LabeledContent("Lecteurs de la caméra",value:String(t.receivers))
                    if let mbps=t.mbps {
                        LabeledContent("OMT · total envoyé",value:rate(mbps))
                        LabeledContent("Images écartées en attente",value:String(t.skipped ?? 0))
                    } else {
                        Text("NDI indique le nombre de connexions. Le trafic de la station inclut toutes ses applications.")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                } else {
                    Text(snapshot.lanes[2].active ? "Mesures indisponibles sur cette version":"Émission caméra arrêtée")
                        .font(.callout).foregroundStyle(.secondary)
                }
                if omt {
                    Button("Tester OMT · TCP 6510") {discovery.check(host)}
                    if !discovery.portState.isEmpty { Text(discovery.portState) }
                }
                Divider()
                Text("Sources visibles depuis cette régie").font(.headline)
                ForEach(discovery.names.keys.sorted(),id:\.self) {name in
                    LabeledContent(name,value:"Port "+String(discovery.names[name] ?? 0))
                }
                if discovery.names.isEmpty {Text("Aucune annonce résolue pour le moment.").foregroundStyle(.secondary)}
                ForEach(discovery.errors.keys.sorted(),id:\.self) {key in
                    Text(key+" · "+(discovery.errors[key] ?? "")).foregroundStyle(.orange)
                }
                Text("Les ports annoncés par Bonjour indiquent où joindre les sources. Seul le test TCP vérifie l’accès OMT, sans lire d’image.")
                    .font(.caption).foregroundStyle(.secondary)
                Button("Relancer la découverte",systemImage:"arrow.clockwise") { discovery.start() }
            }.monospacedDigit().padding(.top,10)
        } label:{
            Label("Diagnostic réseau",systemImage:"network")
        }
        .onChange(of:observing,initial:true) {_,active in
            if active {discovery.start()} else {discovery.stop()}
        }
        #if os(macOS)
        .onReceive(NotificationCenter.default.publisher(for:NSApplication.didBecomeActiveNotification)) { _ in
            if open {discovery.start()}
        }
        #endif
        .onChange(of:omt) {_,_ in discovery.cancelCheck()}
        .onDisappear {discovery.stop()}
    }
}

#if os(macOS)
let appFolder=FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Arborescence")
// One-shot pipe with a random name inside a private directory. No password in
// process arguments, files, preferences, logs, or environment variables.
final class SecretPipe {
    let path:String
    private var fd:Int32 = -1
    init?(_ value:String) {
        path=appFolder.appendingPathComponent("input-"+UUID().uuidString).path
        guard !value.isEmpty,value.utf8.count<=1024,!value.contains("\n"),!value.contains("\0"),
              mkfifo(path,0o600)==0 else{return nil}
        fd=Darwin.open(path,O_RDWR | O_NONBLOCK | O_CLOEXEC)
        guard fd>=0 else{unlink(path);return nil}
        let n=value.utf8.count
        let sent=value.withCString { Darwin.write(fd,$0,n) }
        guard sent==n else{return nil}
    }
    deinit {if fd>=0 {Darwin.close(fd);unlink(path)}}
}
func ssh(_ entry:Entry,interactive:Bool) -> Process {
    let proc=Process()
    proc.executableURL=URL(fileURLWithPath:"/usr/bin/ssh")
    let hosts=appFolder.appendingPathComponent("known_hosts").path
    let key=SHA256.hash(data:Data((entry.target+(entry.identity?.lastPathComponent ?? "")).utf8)).prefix(10).map{String(format:"%02x",$0)}.joined()
    let path=appFolder.appendingPathComponent("s-"+key).path
    let sock=path.utf8.count<85 ? path : "none"
    var trust=["-o","UserKnownHostsFile=\"\(hosts)\" ~/.ssh/known_hosts","-o","StrictHostKeyChecking="+(interactive ? "ask":"yes")]
    if let id=entry.identity {
        trust=["-4","-F","/dev/null","-i",id.path,"-o","IdentitiesOnly=yes","-o","StrictHostKeyChecking=yes",
               "-o","HostKeyAlias="+id.lastPathComponent,"-o","UserKnownHostsFile=\"\(id.path).host\"",
               "-o","GlobalKnownHostsFile=/dev/null","-o","UpdateHostKeys=no"]
    }
    proc.arguments=trust+["-T","-o","ForwardAgent=no","-o","ClearAllForwardings=yes","-o","ConnectTimeout=7",
        "-o","ServerAliveInterval=10","-o","ServerAliveCountMax=2","-o","ControlMaster=auto",
        "-o","ControlPersist=120","-S",sock,
        "-o","NumberOfPasswordPrompts=1","-o","BatchMode="+(interactive ? "no":"yes"),
        entry.target]
    if let ask=Bundle.main.url(forResource:"ArboAsk",withExtension:nil) {
        var env=ProcessInfo.processInfo.environment
        env["SSH_ASKPASS"]=ask.path
        env["SSH_ASKPASS_REQUIRE"]="force"
        env["DISPLAY"]=":0"
        env["ARBO_TARGET"]=entry.target
        proc.environment=env
    }
    return proc
}

struct SSHRetry {
    private(set) var paused=false
    private var delay=4
    // A user may click Connect while the LAN is still coming back. Subsequent
    // attempts always use BatchMode and never reuse a password from the sheet.
    static func networkFailure(_ error:String)->Bool {
        let message=error.lowercased()
        return ["timed out","connection refused","no route to host","network is unreachable",
                "could not resolve hostname"].contains(where:message.contains)
    }
    mutating func pause() { paused=true; delay=4 }
    mutating func reset() { paused=false; delay=4 }
    mutating func next(_ error:String)->Int? {
        let fatal=["permission denied","authentication failed","host key verification failed",
                   "host identification has changed","bad configuration option","too many authentication failures"]
        if fatal.contains(where:error.lowercased().contains) { pause() }
        guard !paused else {return nil}
        defer {delay=min(60,delay*2)}
        return delay
    }
}

final class Station:ObservableObject, Identifiable {
    var id:UUID { entry.id }
    @Published var entry:Entry
    @Published var snapshot=Snapshot()
    @Published var connected=false
    @Published var busy=false
    @Published var status="Hors ligne"
    @Published var alert=""
    @Published var updating=false
    var persist:(()->Void)?
    var changed:(()->Void)?
    private var secret:SecretPipe?
    private var child:Process?
    private var writer:FileHandle?
    private var cache=Data()
    private var timer:Timer?
    private var pending=0
    private var errorText=""
    private var lastAnswer=Date()
    private var lastNotice=""
    private var retry:DispatchWorkItem?
    var waiting:Bool {retry != nil}
    private var policy=SSHRetry()
    var canReconnect:Bool {entry.auto && !policy.paused && !busy && !connected && !updating}
    private func retryLater() {
        guard canReconnect,let seconds=policy.next(errorText) else {return}
        status="Nouvel essai à "+Date().addingTimeInterval(Double(seconds)).formatted(date:.omitted,time:.standard)
        let work=DispatchWorkItem { [weak self] in
            guard let self,self.canReconnect else{return}
            self.connect(false)
        }
        retry=work
        DispatchQueue.main.asyncAfter(deadline:.now()+Double(seconds),execute:work)
    }
    private var dirty:AnyCancellable?
    var anyActive:Bool { snapshot.lanes.contains{$0.active} }
    var online:String { connected ? "En ligne" : status }
    init(_ value:Entry) {
        entry=value
        dirty=$entry.dropFirst().debounce(for:.milliseconds(350),scheduler:RunLoop.main).sink { [weak self] _ in
            self?.persist?()
        }
    }
    func connect(_ interactive:Bool=true,password:String="") {
        guard !busy,!connected,!updating,entry.valid else { return }
        if interactive {policy.reset()}
        retry?.cancel();retry=nil
        busy=true; status="Connexion…"; alert=""; cache.removeAll(); errorText=""; pending=0
        let p=ssh(entry,interactive:interactive),input=Pipe(),out=Pipe(),err=Pipe()
        if !password.isEmpty {
            guard let channel=SecretPipe(password) else {
                busy=false;status="Hors ligne";alert="Canal sécurisé de saisie indisponible";return
            }
            secret=channel
            p.environment?["ARBO_INPUT"]=channel.path
            p.arguments?.insert(contentsOf:["-o","PreferredAuthentications=password"],at:0)
        }
        p.arguments!.append(entry.stationCommand)
        p.standardInput=input; p.standardOutput=out; p.standardError=err
        writer=input.fileHandleForWriting
        child=p
        lastAnswer=Date()
        out.fileHandleForReading.readabilityHandler={ [weak self,weak p] h in
            let data=h.availableData
            if data.isEmpty { h.readabilityHandler=nil; return }
            DispatchQueue.main.async {
                guard let self,let p,self.child===p else{return}
                self.receive(data)
            }
        }
        err.fileHandleForReading.readabilityHandler={ [weak self,weak p] h in
            let data=h.availableData
            if data.isEmpty { h.readabilityHandler=nil; return }
            DispatchQueue.main.async {
                guard let self,let p,self.child===p else{return}
                self.errorText=String(decoding:data.suffix(600),as:UTF8.self).trimmingCharacters(in:.whitespacesAndNewlines)
            }
        }
        p.terminationHandler={ [weak self] done in
            DispatchQueue.main.async {
                guard let self,self.child===done else{return}
                let wasOnline=self.connected
                self.cleanup()
                self.status="Hors ligne"
                self.alert=self.errorText.contains("Permission denied") ? "Cliquez sur Connecter pour saisir les identifiants SSH." : (self.errorText.isEmpty ? "Connexion interrompue · vérifier SSH et la station" : self.errorText)
                if wasOnline || !interactive || SSHRetry.networkFailure(self.errorText) {
                    self.retryLater()
                } else {self.policy.pause()}
                self.changed?()
            }
        }
        do {
            try p.run()
            timer=Timer.scheduledTimer(withTimeInterval:2,repeats:true) { [weak self] _ in
                guard let self else{return}
                if Date().timeIntervalSince(self.lastAnswer) > (self.connected ? 22 : 120) {
                    self.transportLost("Délai de réponse dépassé"); return
                }
                if self.pending==0 { self.send(["op":"status"]) }
            }
            send(["op":"status"])
        } catch { cleanup(); alert=error.localizedDescription;status="Hors ligne" }
        changed?()
    }
    private func receive(_ data:Data) {
        cache.append(data)
        if cache.count>2_000_000 { disconnect();alert="Réponse trop longue";return }
        while let end=cache.firstIndex(of:10) {
            let line=Data(cache[..<end]); cache.removeSubrange(...end)
            guard let s=try? JSONDecoder().decode(Snapshot.self,from:line),
                  s.lanes.count==3,let uid=s.uid else {
                disconnect(); alert="Version de station incompatible · mettre à jour la station"; return
            }
            if !entry.uid.isEmpty && entry.uid != uid {
                disconnect();alert="Identifiant différent · vérifier la station";return
            }
            secret=nil
            policy.reset()
            if entry.uid.isEmpty { entry.uid=uid; if entry.name==entry.host {entry.name=s.hostname ?? entry.host} }
            if !connected && entry.identity != nil {entry.adoptLANName(s.hostname,addresses:s.interfaces)}
            for i in 0..<3 {
                if s.lanes[i].active,let route=s.lanes[i].route {
                    var value=entry.patches[i]; value.apply(route)
                    if value != entry.patches[i] {entry.patches[i]=value}
                } else if i<2 && entry.patches[i].display.isEmpty && s.screens.indices.contains(i) {
                    entry.patches[i].display=s.screens[i]
                } else if i==2 && entry.patches[i].ip.isEmpty && s.interfaces.count==1 {
                    entry.patches[i].ip=s.interfaces[0]
                }
            }
            pending=max(0,pending-1);lastAnswer=Date()
            busy=false;connected=true;status="En ligne";snapshot=s
            if !s.error.isEmpty {alert=s.error}
            if let notice=s.notice,notice != lastNotice {
                lastNotice=notice
                if !notice.isEmpty {alert=notice}
            }
            changed?()
        }
    }
    func send(_ dict:[String:Any]) {
        guard child?.isRunning==true, var data=try? JSONSerialization.data(withJSONObject:dict),
              data.count<65535,pending<16 else{return}
        data.append(10)
        do {try writer?.write(contentsOf:data);pending+=1}
        catch {transportLost(error.localizedDescription)}
    }
    func canStart(_ i:Int)->Bool {
        let p=entry.patches[i]
        guard connected,!snapshot.lanes[i].active,!updating,p.proto=="OMT" || snapshot.ndiReady else{return false}
        if i<2 && !p.supportsRenderer(snapshot) {return false}
        if i<2 && p.reserve==6 && snapshot.adaptivePlayout != true {return false}
        if snapshot.videoOptions != true && (p.preview==true || p.sample=="422" ||
            (p.proto=="OMT" && ((p.quality ?? "SQ") != "SQ" || (p.threads ?? 0) != 0))) { return false }
        if i==2 {
            guard p.supportsTCP(snapshot), p.supportsCamera(snapshot), p.samples.contains(p.sample) else{return false}
            guard snapshot.cameras[p.camera] != nil,p.proto=="NDI" || snapshot.interfaces.contains(p.ip) else{return false}
            if let caps=snapshot.capture?[p.camera] { return caps.validate(p) }
            return p.format==nil && (p.settings ?? [:]).isEmpty && CaptureMode.legacy.contains {
                $0.height==p.height && $0.width==p.captureWidth && $0.rates.contains(p.fps)
            }
        }
        return !p.address.isEmpty && snapshot.screens.contains(p.display)
    }
    func start(_ i:Int) {
        guard canStart(i) else{return}
        alert="";send(entry.patches[i].command(i))
    }
    func stop(_ i:Int) {if connected {send(["op":"stop","lane":i+1])}}
    private func transportLost(_ reason:String) {
        let p=child
        cleanup()
        if p?.isRunning==true {p?.terminate()}
        status="Hors ligne";alert=reason
        retryLater()
        changed?()
    }
    func disconnect() {
        retry?.cancel();retry=nil
        policy.pause()
        let p=child
        cleanup()
        if p?.isRunning==true {p?.terminate()}
        status="Hors ligne";changed?()
    }
    private func cleanup() {
        secret=nil;child=nil;timer?.invalidate();timer=nil;try? writer?.close();writer=nil
        connected=false;busy=false;pending=0
    }
    func update() {
        guard entry.windows != true,connected,!anyActive,!updating,
              let url=Bundle.main.url(forResource:"station",withExtension:"tar") else{return}
        let p=ssh(entry,interactive:true)
        p.arguments!.append("cd ~/Arborescence && bash pi/update.sh")
        let log=Pipe()
        do {
            p.standardInput=try FileHandle(forReadingFrom:url)
            p.standardError=log;p.standardOutput=log
            try p.run()
            disconnect();updating=true;status="Mise à jour…"
            DispatchQueue.global().async {
                let text=String(decoding:log.fileHandleForReading.readDataToEndOfFile().suffix(900),as:UTF8.self)
                p.waitUntilExit()
                DispatchQueue.main.async {
                    self.updating=false;self.policy.reset();self.connect(false)
                    self.alert=p.terminationStatus==0 ? "Station mise à jour" : "Échec de mise à jour · "+text
                }
            }
        } catch {alert=error.localizedDescription}
    }
}

struct SceneFile:Codable { var name:String;var patches:[String:[Patch]] }
final class Fleet:ObservableObject {
    @Published var stations=[Station]()
    @Published var found=[String:Found]()
    @Published var page="overview"
    @Published var warning=""
    @Published var scenes=[SceneFile]()
    let bonjour=Bonjour()
    private var loginMode=false
    private let storage:URL
    private let presets:URL
    @Published var editor:Entry?
    var current:Station? { stations.first{$0.id.uuidString==page} }
    var online:[Station] { stations.filter{$0.connected} }
    var nearby:[Found] {
        var seen=Set<String>()
        return found.values.sorted{$0.name<$1.name}.filter { f in
            seen.insert(f.id).inserted && !stations.contains{$0.entry.uid==f.id || $0.entry.host==f.host}
        }
    }
    init(folder:URL=appFolder) {
        storage=folder.appendingPathComponent("stations.json")
        presets=folder.appendingPathComponent("scenes.json")
        do {try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])}
        catch {warning=error.localizedDescription}
        if let data=try? Data(contentsOf:storage),let entries=try? JSONDecoder().decode([Entry].self,from:data) {
            for e in entries where e.valid && e.patches.count==3 { _=register(e) }
        }
        if let data=try? Data(contentsOf:presets),let list=try? JSONDecoder().decode([SceneFile].self,from:data) {scenes=list}
        bonjour.available={ [weak self] in
            if self?.warning.hasPrefix("Bonjour indisponible")==true {self?.warning=""}
        }
        bonjour.failure={ [weak self] in self?.warning=$0 }
        bonjour.change={ [weak self] name,item in
            guard let self else{return}
            self.found[name]=item
            if let item,let s=self.stations.first(where:{$0.entry.uid==item.id}),s.canReconnect,
               self.editor==nil && !self.loginMode {
                if s.entry.identity != nil && s.entry.host != item.host && !s.entry.host.hasSuffix(".local") {
                    s.entry.host=item.host
                }
                if s.entry.host==item.host || s.entry.host.hasSuffix(".local") {s.connect(false)}
            }
        }
    }
    func start(_ args:[String]) {
        loginMode=args==["--login"]
        bonjour.start()
        if args==["--login"],let first=stations.first {
            page=first.id.uuidString
            DispatchQueue.main.asyncAfter(deadline:.now()+0.5){self.editor=first.entry;self.loginMode=false}
        } else {
            for s in stations where s.entry.auto {s.connect(false)}
        }
    }
    @discardableResult func register(_ e:Entry)->Station {
        let station=Station(e)
        station.changed={ [weak self] in self?.objectWillChange.send() }
        station.persist={ [weak self] in self?.save() }
        stations.append(station);return station
    }
    func save() {
        do {
            try JSONEncoder().encode(stations.map{$0.entry}).write(to:storage,options:.atomic)
            try JSONEncoder().encode(scenes).write(to:presets,options:.atomic)
        }catch {warning=error.localizedDescription}
        objectWillChange.send()
    }
    func remember(_ name:String) {
        var map=[String:[Patch]]()
        for s in stations {map[s.id.uuidString]=s.entry.patches}
        scenes.removeAll{$0.name==name}
        scenes.append(SceneFile(name:name,patches:map));save()
    }
    func recall(_ scene:SceneFile) {
        for s in stations {
            guard let p=scene.patches[s.id.uuidString],p.count==3 else {continue}
            for i in 0..<3 where !s.connected || !s.snapshot.lanes[i].active {s.entry.patches[i]=p[i]}
        }
        save()
    }
    func quit() {bonjour.stop();save();stations.forEach{$0.disconnect()}}
}
#endif
