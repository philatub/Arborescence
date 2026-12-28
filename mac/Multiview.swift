import AppKit
import MetalKit
import SwiftUI

struct MonitorInput: Equatable {
    var ndi = false
    var value = ""
    var endpoint = ""
    var source: String {
        if ndi && !endpoint.isEmpty { return "ndi://" + endpoint }
        return value.trimmingCharacters(in: .whitespacesAndNewlines)
    }
    var valid: Bool {
        if source.isEmpty { return true }
        if ndi { return source.utf8.count <= 512 && !source.contains("\0") }
        let parts = source.split(separator:":", omittingEmptySubsequences:false)
        var addr = in_addr()
        return parts.count == 2 && parts[1].count <= 5 && parts[1].allSatisfy({ $0.isASCII && $0.isNumber }) && inet_pton(AF_INET,String(parts[0]),&addr) == 1
            && UInt16(parts[1]).map { $0 > 0 } == true
    }
}

// This handle is accessed only on the main thread. The receiver threads and
// their shared surfaces remain alive until the last view releases the handle.
final class MonitorHandle {
    let ptr: UnsafeMutableRawPointer
    init?(_ inputs:[MonitorInput]) {
        guard let p = mv_open(inputs[0].source,inputs[0].ndi,inputs[1].source,inputs[1].ndi) else {return nil}
        ptr = p
    }
    func read() -> MVStats {
        var result=MVStats()
        mv_status(ptr,&result)
        return result
    }
    deinit {
        let address = UInt(bitPattern:ptr)
        DispatchQueue.global(qos:.utility).async {mv_close(UnsafeMutableRawPointer(bitPattern:address))}
    }
}

final class Monitor:ObservableObject {
    @Published var inputs=[MonitorInput(),MonitorInput()]
    @Published var session:MonitorHandle?
    @Published var stats=MVStats()
    @Published var rates=[0.0,0.0]
    @Published var discovered=[[String]]()
    @Published var searching=false
    @Published var notice=""
    @Published var focus:Int?
    private var timer:Timer?
    private var previous=MVStats()
    private var lastTime=0.0
    var canStart:Bool {
        inputs.allSatisfy(\.valid) && inputs.contains{!$0.source.isEmpty}
            && (inputs[0].ndi != inputs[1].ndi || inputs[0].source != inputs[1].source)
    }
    func refresh(_ ips:[String],completion:(()->Void)?=nil) {
        guard !searching else{return}
        searching=true
        let extra=Set(ips.filter { ip in
            var addr=in_addr()
            return inet_pton(AF_INET,ip,&addr)==1
        }).sorted().joined(separator:",")
        DispatchQueue.global(qos:.userInitiated).async {
            let ptr=mv_sources(extra)
            let rows=ptr.flatMap { try? JSONDecoder().decode([[String]].self,from:Data(String(cString:$0).utf8)) }
            if let ptr { mv_free(ptr) }
            DispatchQueue.main.async {
                self.discovered=(rows ?? []).filter{$0.count==2}
                self.searching=false
                self.notice=rows==nil ? "Runtime NDI indisponible sur ce Mac." : ""
                completion?()
            }
        }
    }
    func start() {
        guard session==nil,canStart else{return}
        previous=MVStats()
        stats=previous
        rates=[0,0]
        lastTime=ProcessInfo.processInfo.systemUptime
        session=MonitorHandle(inputs)
        timer=Timer.scheduledTimer(withTimeInterval:0.5,repeats:true){[weak self] _ in
            guard let self,let current=self.session?.read() else{return}
            let t=ProcessInfo.processInfo.systemUptime,dt=t-self.lastTime
            if dt>=1 {
                self.rates=[Double(current.left.decoded-self.previous.left.decoded)/dt,
                            Double(current.right.decoded-self.previous.right.decoded)/dt]
                self.previous=current
                self.lastTime=t
            }
            self.stats=current
        }
    }
    func stop() {
        timer?.invalidate()
        timer=nil
        session=nil
        focus=nil
    }
    // Local acceptance test. It uses the two real MTKViews, never starts SEND,
    // reports counters only, and never saves the laboratory inputs to the fleet.
    func measure(_ args:[String]) {
        guard args.count==7,["NDI","OMT"].contains(args[1]),let seconds=Int(args[2]),(5...600).contains(seconds) else {NSApp.terminate(nil);return}
        let launch = {
            for i in 0..<2 {
                let name=args[3+i],ip=args[5+i]
                if args[1]=="NDI" {
                    let matches=self.discovered.filter{$0[0].hasSuffix(" ("+name+")") && $0[1].hasPrefix(ip+":")}
                    guard matches.count==1 else {print("Source NDI absente ou ambiguë");NSApp.terminate(nil);return}
                    self.inputs[i]=MonitorInput(ndi:true,value:matches[0][0],endpoint:matches[0][1])
                } else {self.inputs[i]=MonitorInput(value:name)}
            }
            guard self.canStart else {print("Sources invalides ou identiques"); NSApp.terminate(nil);return}
            self.start()
            let timeout=ProcessInfo.processInfo.systemUptime+20
            var first:MVStats?
            var begin=0.0
            var nextReport=60.0
            Timer.scheduledTimer(withTimeInterval:0.05,repeats:true){timer in
                guard let s=self.session?.read() else {timer.invalidate();return}
                let t=ProcessInfo.processInfo.systemUptime
                if first==nil {
                    if s.left.drawn>=15 && s.right.drawn>=15 {
                        first=s; begin=t
                    } else if t>timeout {
                        print("Multiview sans image",s.left.state,s.right.state,s.left.drawn,s.right.drawn)
                        timer.invalidate();self.stop();NSApp.terminate(nil)
                    }
                    return
                }
                let dt=t-begin
                let finished=dt>=Double(seconds)
                guard finished || dt>=nextReport,let a=first else{return}
                nextReport+=60
                func delta(_ x:MVLane,_ y:MVLane)->[String:Any] {
                    ["decoded":y.decoded-x.decoded,"updated":y.updated-x.updated,
                     "drawn":y.drawn-x.drawn,"fps":Double(y.decoded-x.decoded)/dt,
                     "workMs":y.totalWorkMs-x.totalWorkMs,"overBudget":y.overBudget-x.overBudget,
                     "overwritten":y.overwritten-x.overwritten,"discarded":y.discarded-x.discarded,"over200":y.gaps-x.gaps,
                     "late":y.late-x.late,"maxGapWithWarmup":y.maxGap]
                }
                let report:[String:Any]=["protocol":args[1],"seconds":dt,"both":s.both-a.both,
                    "ticks":s.ticks-a.ticks,"lanes":[delta(a.left,s.left),delta(a.right,s.right)]]
                if let data=try? JSONSerialization.data(withJSONObject:report) {
                    print(finished ? "MVRESULT":"MVPROGRESS",String(decoding:data,as:UTF8.self));fflush(stdout)
                }
                if finished {timer.invalidate();self.stop();NSApp.terminate(nil)}
            }
        }
        if args[1]=="NDI" {refresh(Array(args.suffix(2)),completion:launch)} else {launch()}
    }
}

struct VideoSurface:NSViewRepresentable {
    let owner:MonitorHandle
    let index:Int
    final class Drawer:NSObject,MTKViewDelegate {
        let handle:MonitorHandle
        let index:Int
        var shown:UInt64=0
        init(_ h:MonitorHandle,_ i:Int){handle=h;index=i}
        func mtkView(_ view:MTKView,drawableSizeWillChange size:CGSize){shown=0}
        func draw(in view:MTKView) {
            let r=handle.read()
            let serial=(index==0 ? r.left:r.right).updated
            guard serial>0,serial != shown,let drawable=view.currentDrawable else{return}
            if mv_draw(handle.ptr,Int32(index),Unmanaged.passUnretained(drawable as AnyObject).toOpaque()){
                shown=serial
            }
        }
    }
    func makeCoordinator()->Drawer { Drawer(owner,index) }
    func makeNSView(context:Context)->MTKView {
        let v=MTKView(frame:.zero,device:MTLCreateSystemDefaultDevice())
        v.colorPixelFormat = .bgra8Unorm
        v.preferredFramesPerSecond=30
        v.delegate=context.coordinator
        return v
    }
    func updateNSView(_ v:MTKView,context:Context){}
    static func dismantleNSView(_ v:MTKView,coordinator:Drawer){v.isPaused=true;v.delegate=nil}
}

struct MultiviewPage:View {
    @EnvironmentObject var f:Fleet
    @ObservedObject var monitor:Monitor
    var ips:[String]{f.online.flatMap{$0.snapshot.interfaces}}
    var active:Bool { monitor.session != nil }
    var body:some View {
        Header(title:"Multiview",subtitle:"Deux sources UHD · 15 i/s · SDR BT.709 · Metal"){
            Button(monitor.searching ? "Recherche…" : "Actualiser",systemImage:"arrow.clockwise") {
                f.online.forEach{$0.send(["op":"refresh"])}
                monitor.refresh(ips)
            }.disabled(monitor.searching)
            Button(active ? "Arrêter l’aperçu" : "Ouvrir l’aperçu",systemImage:active ? "stop.fill":"play.fill") {
                if active {monitor.stop()} else {monitor.start()}
            }.buttonStyle(.borderedProminent).disabled(!active && !monitor.canStart)
        }
        if !monitor.notice.isEmpty { Text(monitor.notice).foregroundStyle(.orange) }
        HStack(alignment:.top,spacing:12) {
            ForEach(0..<2,id:\.self) { i in
                if monitor.focus==nil || monitor.focus==i {
                    ChannelView(monitor:monitor,input:$monitor.inputs[i],index:i)
                }
            }
        }
        if active {
            let t=monitor.stats
            HStack(spacing:18){
                Metric(name:"RÉSERVE COMMUNE",value:number(t.reserveMs)+" ms")
                Metric(name:"ÉCART ESTIMÉ",value:t.both==0 || t.left.age>1 || t.right.age>1 ? "—":number(t.skewMs)+" ms")
                Metric(name:"GPU METAL",value:number(t.gpuMs)+" ms")
                Metric(name:"CYCLES CONJOINTS",value:t.ticks==0 || monitor.inputs.contains(where:{$0.source.isEmpty}) ? "—":number(100*Double(t.both)/Double(t.ticks))+" %")
            }.panel()
            Text("Réserve adaptative de 1 à 6 images. L’écart compare les horodatages recalés sur le Mac. Les cycles conjoints renouvellent les deux images ensemble.").font(.callout).foregroundStyle(.secondary)
        } else {
            Text("Lancer l’émission sur chaque station, cliquer sur Actualiser, choisir les sources, puis ouvrir l’aperçu. Une voie peut rester vide. Arrêter l’aperçu laisse les émissions actives.").foregroundStyle(.secondary)
        }
    }
}

struct ChannelView:View {
    @EnvironmentObject var f:Fleet
    @ObservedObject var monitor:Monitor
    @Binding var input:MonitorInput
    let index:Int
    var lane:MVLane {index==0 ? monitor.stats.left:monitor.stats.right}
    var online:Bool {monitor.session != nil}
    var status:String {
        if !online || input.source.isEmpty {return "En attente"}
        switch lane.state {
        case -4:return "Erreur Metal ou VMX"
        case -3:return "NDI indisponible"
        case -2:return "Format incompatible"
        case -1:return "Reconnexion…"
        case 1:return lane.age>1 ? "Signal interrompu":"En direct"
        default:return "Connexion…"
        }
    }
    func select(_ value:String,_ endpoint:String=""){input.value=value;input.endpoint=endpoint}
    var menu:some View {
        Menu {
            Button("Aucune source"){select("")}
            if input.ndi {
                ForEach(Array(monitor.discovered.enumerated()),id:\.offset){ _,row in
                    Button(row[0]){select(row[0],row[1])}
                }
                ForEach(Array(Set(f.online.flatMap{$0.snapshot.ndi})).sorted(),id:\.self){name in
                    if !monitor.discovered.contains(where:{$0.first==name}){Button(name){select(name)}}
                }
            } else {
                ForEach(f.online){s in
                    ForEach(s.snapshot.interfaces,id:\.self){ip in
                        Button(s.entry.name+" · "+ip){select(ip+":6510")}
                    }
                }
                ForEach(Array(Set(f.online.flatMap{Array($0.snapshot.sources.keys)})).sorted(),id:\.self){key in
                    Button(key){select(key)}
                }
            }
        } label: {Label("Sources",systemImage:"list.bullet")}
        .fixedSize()
    }
    var body:some View {
        VStack(alignment:.leading,spacing:11) {
            HStack {
                Text(index==0 ? "VOIE A":"VOIE B").eyebrow()
                Spacer()
                Picker("Protocole",selection:Binding(get:{input.ndi},set:{input=MonitorInput(ndi:$0)})){
                    Text("OMT").tag(false); Text("NDI").tag(true)
                }.labelsHidden().pickerStyle(.segmented).frame(width:128).disabled(online)
                Button {monitor.focus=monitor.focus==nil ? index:nil} label:{
                    Image(systemName:monitor.focus==nil ? "arrow.up.left.and.arrow.down.right":"rectangle.split.2x1")
                }.help(monitor.focus==nil ? "Agrandir cette voie":"Afficher la mosaïque")
            }
            HStack{
                TextField(input.ndi ? "Nom NDI complet":"IPv4:port",text:Binding(get:{input.value},set:{select($0)}))
                menu
            }.disabled(online)
            if !input.valid {Text("Adresse ou nom de source invalide").font(.caption).foregroundStyle(.orange)}
            Color.black.aspectRatio(16/9,contentMode:.fit)
                .overlay {
                    if let handle=monitor.session,!input.source.isEmpty {
                        VideoSurface(owner:handle,index:index).id(ObjectIdentifier(handle))
                    }
                }
                .overlay {
                    if !online || input.source.isEmpty || lane.updated==0 {
                        VStack(spacing:8){
                            Image(systemName:"video").font(.title2)
                            Text(status)
                        }.foregroundStyle(.white.opacity(0.7))
                    }
                }
                .overlay(alignment:.topLeading){
                    if online && !input.source.isEmpty {
                        HStack(spacing:6){
                            Circle().fill(lane.state==1 && lane.age<=1 ? Color.green:Color.orange).frame(width:7,height:7)
                            Text(status).font(.caption.bold())
                        }.foregroundStyle(.white).padding(7).background(.black.opacity(0.72),in:Capsule()).padding(9)
                    }
                }
                .clipShape(RoundedRectangle(cornerRadius:7))
            if online && !input.source.isEmpty {
                HStack{
                    Text(number(monitor.rates[index])+" i/s").bold()
                    Spacer()
                    Text("File · \(lane.depth)/9")
                    Spacer()
                    Text(number(lane.waitMs)+" ms")
                }.monospacedDigit()
                Text("\(lane.decoded) décodées · \(lane.discarded) écartées · \(lane.gaps) pauses > 200 ms")
                    .font(.caption).foregroundStyle(.secondary).monospacedDigit()
            }
        }.panel()
    }
}
