import SwiftUI
import AppKit

let accent=Color(red:0.03,green:0.61,blue:0.57)
let panelColor=Color(nsColor:.controlBackgroundColor)
func number(_ x:Double?)->String { x.map{String(format:"%.1f",$0).replacingOccurrences(of:".",with:",")} ?? "—" }
extension View {
    func panel()->some View {
        self.padding(16).frame(maxWidth:.infinity,alignment:.leading)
            .background(panelColor,in:RoundedRectangle(cornerRadius:13))
            .overlay(RoundedRectangle(cornerRadius:13).stroke(.primary.opacity(0.08)))
    }
    func eyebrow()->some View {self.font(.system(size:11,weight:.semibold)).tracking(1).foregroundStyle(.secondary)}
}
struct Status:View {
    @ObservedObject var s:Station
    var body:some View {
        HStack(spacing:6){
            Circle().fill(s.connected ? Color.green : (s.busy || s.updating ? .orange:.secondary)).frame(width:8,height:8)
            Text(s.online).font(.callout).foregroundStyle(.secondary)
            if s.connected, let version=s.snapshot.version, !version.isEmpty {
                Text("·  "+version).font(.callout).monospacedDigit().foregroundStyle(.secondary)
            }
        }
    }
}
struct Header<Content:View>:View {
    let title:String,subtitle:String
    @ViewBuilder var content:()->Content
    var body:some View {
        HStack(spacing:16){
            VStack(alignment:.leading,spacing:4){
                Text(title).font(.system(size:26,weight:.bold))
                Text(subtitle).foregroundStyle(.secondary).textSelection(.enabled)
            }
            Spacer()
            content()
        }.padding(.bottom,5)
    }
}
struct Metric:View {
    let name,value:String
    var body:some View {
        VStack(alignment:.leading,spacing:5){
            Text(name).eyebrow()
            Text(value).monospacedDigit().font(.system(size:15,weight:.medium)).lineLimit(1).minimumScaleFactor(0.8)
        }.frame(maxWidth:.infinity,alignment:.leading)
    }
}
struct Health:View {
    let data:Snapshot
    var body:some View {
        HStack(spacing:16) {
            Metric(name:"CPU",value:number(data.cpu)+" %").frame(maxWidth:96)
            Metric(name:"RÉCEPTION",value:number(data.rx)+" Mbit/s")
            Metric(name:"ÉMISSION",value:number(data.tx)+" Mbit/s")
            Metric(name:"ÉCRANS",value:String(data.screens.count)).frame(maxWidth:85)
            VStack(alignment:.leading,spacing:5){
                Text("PROCESSEUR").eyebrow()
                Text(data.health).monospacedDigit().foregroundStyle(data.health.contains("Limitation") || data.health.contains("tension") ? .orange:Color.primary)
            }
        }
    }
}
struct ActionButton:View {
    @ObservedObject var s:Station
    let i:Int
    var body:some View {
        let active=s.snapshot.lanes[i].active && s.connected
        Button {
            if active {s.stop(i)} else {s.start(i)}
        } label:{
            Label(active ? "Arrêter":(i==2 ? "Émettre":"Recevoir"),systemImage:active ? "stop.fill":"play.fill")
                .frame(minWidth:82)
        }.buttonStyle(.borderedProminent).tint(active ? .red:accent).disabled(!active && !s.canStart(i))
    }
}
struct ProtocolChoice:View {
    @Binding var p:Patch
    let ready:Bool
    var body:some View {
        Picker("Protocole",selection:$p.proto){
            Text("OMT").tag("OMT")
            Text("NDI").tag("NDI").disabled(!ready)
        }.labelsHidden().pickerStyle(.segmented).frame(width:116)
        .onChange(of:p.proto){old,new in
            if old != new && new=="NDI" {p.sync=false}
        }
    }
}
struct LatencyPicker:View {
    var adaptive:Bool
    @Binding var p:Patch
    var body:some View {
        Picker("Latence",selection:$p.reserve) {
            Text("Ultra Low Latency · 0 image").tag(0)
            Text("Live · 1 image").tag(1)
            Text("Synchronisé · 2 images").tag(2)
            Text("Sécurisé · 4 images").tag(4)
            if adaptive || p.reserve==6 {
                Text(adaptive ? "Adaptatif · 1 à 6 images" : "Adaptatif · mise à jour requise").tag(6).disabled(!adaptive)
            }
        }.frame(width:260)
        .help("Réserve à la cadence de la source. Une image dure 33,3 ms à 30 i/s et 16,7 ms à 60 i/s.")
    }
}
struct InputRow:View {
    @ObservedObject var s:Station
    @Binding var p:Patch
    var i:Int
    var compact=false
    var body:some View {
        let lane=s.snapshot.lanes[i]
        let active=lane.active && s.connected
        VStack(alignment:.leading,spacing:12) {
            HStack {
                Image(systemName:"display").foregroundStyle(accent).font(.title3)
                Text(compact ? s.entry.name : "RECEIVE  \(i+1)").font(.headline)
                if compact {Text("·  \(i+1)").foregroundStyle(.secondary)}
                TextField("Nom du projecteur",text:$p.title).textFieldStyle(.plain).frame(maxWidth:190)
                Spacer()
                Text(s.connected ? lane.state : "Hors ligne").font(.callout).foregroundStyle(.secondary).lineLimit(2)
                if active && (lane.frames ?? 0)>0 {
                    Text("Total · \(lane.dropped ?? 0)").foregroundStyle((lane.dropped ?? 0)>0 ? .orange:.secondary)
                }
            }
            HStack(spacing:10){
                Group {
                    ProtocolChoice(p:$p,ready:s.snapshot.ndiReady)
                    TextField(p.proto=="OMT" ? "Adresse IP:port" : "Nom complet de la source",text:$p.address)
                        .textFieldStyle(.roundedBorder).frame(minWidth:138)
                    Menu("Sources"){
                        if p.proto=="OMT" {
                            ForEach(s.snapshot.sources.keys.sorted(),id:\.self){addr in
                                Button((s.snapshot.sources[addr] ?? addr)+"  ·  "+addr) {p.address=addr}
                            }
                            if s.snapshot.sources.isEmpty { Text("Aucune source OMT annoncée") }
                        } else {
                            ForEach(s.snapshot.ndi,id:\.self){name in Button(name){p.address=name}}
                            if s.snapshot.ndi.isEmpty {Text("Aucune source NDI annoncée")}
                        }
                    }.frame(width:94)
                    Picker("Sortie",selection:$p.display){
                        if !s.snapshot.screens.contains(p.display) {Text(p.display.isEmpty ? "Écran" : p.display+" ?").tag(p.display)}
                        ForEach(s.snapshot.screens,id:\.self){Text($0).tag($0)}
                    }.labelsHidden().frame(width:117)
                }.disabled(active)
                ActionButton(s:s,i:i)
            }
            if s.snapshot.vulkanAvailable == true || p.useVulkan {
                HStack {
                    Picker("Rendu",selection:$p.useVulkan) {
                        Text("Auto").tag(false)
                        Text("Vulkan").tag(true).disabled(s.snapshot.vulkanAvailable != true)
                    }.pickerStyle(.segmented).frame(width:215).disabled(active)
                    if active {
                        Text(lane.engineLabel).foregroundStyle(lane.vulkanFallback == true ? .orange : Color.secondary)
                        Text(lane.gpu ?? "").foregroundStyle(.secondary).lineLimit(1)
                    } else {
                        Text(s.snapshot.vulkanAvailable == true ? "Vulkan · plein écran 1080p, flux principal" : "Vulkan indisponible · choisir Auto")
                            .foregroundStyle(.secondary).lineLimit(1)
                    }
                }.font(.callout)
            }
            HStack(spacing:24) {
                Toggle("Plein écran",isOn:$p.full).disabled(active || p.useVulkan)
                LatencyPicker(adaptive:s.snapshot.adaptivePlayout==true,p:$p).disabled(active)
                if p.proto=="NDI" && s.snapshot.videoOptions==true {
                    Picker("NDI",selection:Binding(get:{p.preview ?? false},set:{p.preview=$0})) {
                        Text("Principal").tag(false)
                        Text("Aperçu").tag(true)
                    }.disabled(active || p.useVulkan).frame(width:158)
                } else {
                Toggle("Horloge OMT",isOn:$p.sync).disabled(active || p.proto=="NDI" || p.reserve==0 || p.reserve==6)
                    .help("Pour les sources Arborescence horodatées et les stations à l’heure.")
                }
                Spacer()
                if active, p.reserve==6, let depth=lane.queueTarget {
                    Text("Cible \(depth) im.").monospacedDigit().help("Réserve ajustée selon la régularité des arrivées.")
                }
                if let ms=lane.queueMs,active {
                    Text("File "+number(ms)+" ms").monospacedDigit()
                        .help("Attente médiane avant rendu sur les 180 dernières demandes. P95 "+number(lane.queueP95)+" ms.")
                }
                if let delay=s.snapshot.phase?[p.display],active {Text("Correction  +"+number(delay)+" ms").foregroundStyle(.secondary)}
            }.font(.callout)
        }.panel()
    }
}
struct CaptureAdjustments:View {
    @ObservedObject var s:Station
    @Binding var p:Patch
    let caps:CameraCaps
    @State private var draft:[String:Double]?
    private var live:Bool {s.connected && s.snapshot.lanes[2].active}
    private var values:[String:Double] { (live ? draft : nil) ?? p.settings ?? [:] }
    private func limit(_ c:CaptureControl) -> Double {
        let maxValue=c.key=="ExposureTime" ? min(c.max,floor(1_000_000/p.fps)) : c.max
        return c.min + max(1,floor((maxValue-c.min)/c.step+1e-7))*c.step
    }
    private func automatic(_ c:CaptureControl) -> Bool {
        guard let mode=c.mode,let m=caps.controls.first(where:{$0.key==mode}) else{return false}
        return (values[mode] ?? m.value) != c.manual
    }
    private func binding(_ c:CaptureControl) -> Binding<Double> {
        let initial=c.key=="ColourTemperature" && c.value<=c.min ? 5600 : c.value
        return Binding(get:{values[c.key] ?? min(limit(c),max(c.min,initial))},set:{ value in
            guard value.isFinite else{return}
            var next=values
            let snapped=c.min+((value-c.min)/c.step).rounded()*c.step
            next[c.key]=max(c.min,min(limit(c),snapped))
            if let k=c.mode,let m=c.manual {next[k]=m}
            for child in caps.controls where child.mode==c.key && child.manual != value {
                next.removeValue(forKey:child.key)
            }
            if live {draft=next} else {p.settings=next}
        })
    }
    var body:some View {
        VStack(alignment:.leading,spacing:9) {
            HStack {
                Label("Réglages de capture",systemImage:"slider.horizontal.3").font(.headline)
                Spacer()
                if live {
                    Text(s.snapshot.captureResult ?? "").font(.caption).foregroundStyle(.secondary)
                    Button("Annuler"){draft=nil}.disabled(draft==nil)
                    Button("Appliquer"){
                        if let draft {
                            s.alert=""
                            s.send(["op":"adjust","camera":p.camera,"settings":draft])
                            self.draft=nil
                        }
                    }.disabled(draft==nil || (values["ExposureTime"] ?? 0)>1_000_000/p.fps)
                } else {
                    Button("Effacer les modifications"){p.settings=nil}.disabled(values.isEmpty)
                }
            }
            if (values["ExposureTime"] ?? 0)>1_000_000/p.fps {
                Text("Temps de pose trop long à cette cadence. Maximum \(Int(1_000_000/p.fps)) µs.").foregroundStyle(.orange)
            }
            Grid(alignment:.leading,horizontalSpacing:12,verticalSpacing:6) {
                ForEach(caps.controls) { c in
                    let v=binding(c)
                    GridRow {
                        Text(c.label+(automatic(c) ? " · Auto":"")).lineLimit(2).frame(width:205,alignment:.leading)
                        if let choices=c.choices {
                            Picker(c.label,selection:v) {
                                ForEach(choices.keys.compactMap{Int($0)}.sorted(),id:\.self) { i in
                                    Text(choices[String(i)] ?? String(i)).tag(Double(i))
                                }
                            }.labelsHidden().frame(maxWidth:260).gridCellColumns(3)
                        } else {
                            Slider(value:v,in:c.min...limit(c)).accessibilityLabel(c.label)
                                .opacity(automatic(c) ? 0.6 : 1)
                            TextField(c.label,value:v,format:.number.precision(.fractionLength(0...3)))
                                .frame(width:88).monospacedDigit()
                            Stepper(c.label,value:v,in:c.min...limit(c),step:c.step).labelsHidden()
                        }
                    }
                    .help(c.mode==nil ? "De \(c.min) à \(c.max)" : "Modifier ce réglage active le mode manuel.")
                }
            }
            Text(live ? "Appliquer transmet les réglages à la prochaine image. Arrêter l’émission pour changer de profil." :
                    "Les valeurs sont des consignes. Un réglage indiqué « Auto » passe en manuel dès sa modification.")
                .font(.caption).foregroundStyle(.secondary)
        }.onChange(of:live){_,_ in draft=nil}
    }
}
struct VideoOptions:View {
    @Binding var p:Patch
    let locked:Bool
    let stats:VideoStats?
    let profiles:[CaptureMode]
    private var csiModes:[CaptureMode] {
        guard p.camera.hasPrefix("csi:") else{return []}
        return profiles.filter { $0.width==p.captureWidth && $0.height==p.height &&
            $0.rates.contains(p.fps) && ["YUV420","UYVY-CSI"].contains($0.format) }
    }
    private var samples:[String] {
        csiModes.count==2 ? ["420","422"] : p.samples
    }
    private var sampling:Binding<String> {
        Binding(get:{p.sample},set:{code in
            if let mode=csiModes.first(where:{$0.format==(code=="422" ? "UYVY-CSI":"YUV420")}) {
                p.select(mode)
            }
            p.sampling=code
            if !p.canProcess {p.transform=nil}
        })
    }
    var body:some View {
        VStack(alignment:.leading,spacing:8) {
            HStack {
                if p.proto=="OMT" {
                    Picker("Qualité",selection:Binding(get:{p.quality ?? "SQ"},set:{p.quality=$0})) {
                        Text("LQ · Économique").tag("LQ")
                        Text("SQ · Standard").tag("SQ")
                        Text("HQ · Haute qualité").tag("HQ")
                    }
                    Picker("Threads",selection:Binding(get:{p.threads ?? 0},set:{p.threads=$0})) {
                        Text("Auto").tag(0)
                        ForEach(1...4,id:\.self) {n in Text(String(n)).tag(n)}
                    }.frame(width:140)
                    Text("Cible ≈ "+number(p.target)+" Mbit/s").font(.callout)
                } else {
                    Text("NDI · Compression automatique").foregroundStyle(.secondary)
                }
                Spacer()
                Picker("YUV",selection:sampling) {
                    ForEach(samples,id:\.self) {n in Text(n=="420" ? "4:2:0" : "4:2:2").tag(n)}
                }.frame(width:116).disabled(samples.count<2)
                .help("Échantillonnage à l’entrée de l’encodeur. Dépend du format de la source.")
            }.disabled(locked)
            if let v=stats, locked {
                HStack(spacing:16) {
                    Text(number(v.fps)+" i/s")
                    if let rate=v.mbps {
                        Text(number(rate)+" Mbit/s")
                        Text(number(v.ratio)+" ∶ 1")
                        Text("Encodage "+number(v.encodeMs)+" ms")
                        Text(String(v.threads ?? 0)+" threads")
                    }
                    Text((v.estimated ? "Déficit estimé " : "Pertes CSI ")+String(v.lost)+" ("+number(v.lossPct)+" %)")
                        .foregroundStyle(v.lost>0 ? .orange:.secondary)
                }.font(.callout).monospacedDigit()
                .help("Débit vidéo VMX hors réseau. Les pertes CSI sont relevées par numéro de séquence. Sur USB, le déficit est estimé par rapport à la cadence demandée.")
                if let tcp=v.tcp, p.proto=="OMT" {
                    HStack(spacing:16) {
                        Text(["adaptive":"TCP · adaptatif","spread":"TCP · 32 Kio","balanced":"TCP · 16 Kio","paced":"TCP · 8 Kio"][v.tcpMode ?? ""] ?? "TCP · direct")
                        Text("Aller-retour "+number(Double(tcp.rttUs)/1000)+" ms")
                        if let ratio=tcp.retransmittedPercent {
                            Text("Retransmis "+String(format:"%.3f",ratio).replacingOccurrences(of:".",with:",")+" %")
                        }
                        Text("Expirations "+String(tcp.timeoutEpisodes))
                            .foregroundStyle(tcp.timeoutEpisodes>0 ? .orange:.secondary)
                    }.font(.callout).monospacedDigit()
                    .help("Depuis la connexion du lecteur, "+String(tcp.bytesRetrans)+" octets retransmis et "+String(tcp.fastRetrans)+" déclenchements de retransmission rapide. Une expiration peut entraîner plusieurs tentatives. L’aller-retour TCP exclut le traitement vidéo.")
                }
            }
        }
    }
}

struct CameraRow:View {
    @ObservedObject var s:Station
    @Binding var p:Patch
    private var caps:CameraCaps? {s.snapshot.capture?[p.camera]}
    private var profiles:[CaptureMode] {caps?.profiles ?? CaptureMode.legacy}
    private var selected:CaptureMode? {
        if let caps {return caps.match(p)}
        return profiles.first(where:{$0.height==p.height && $0.width==p.captureWidth && p.format==nil})
    }
    private var device:Binding<String> {
        Binding(get:{p.camera},set:{p.selectCamera($0,s.snapshot.capture?[$0])})
    }
    private var profile:Binding<String> {
        Binding(get:{selected?.id ?? ""},set:{ id in
            if let m=profiles.first(where:{$0.id==id}) {p.select(m)}
        })
    }
    var body:some View {
        let lane=s.snapshot.lanes[2]
        let locked=s.connected && lane.active
        VStack(alignment:.leading,spacing:12){
            HStack {
                Image(systemName:"video").foregroundStyle(accent).font(.title3)
                Text("SEND  ·  Capture").font(.headline)
                Spacer()
                Text(s.connected ? (locked && s.snapshot.videoStats != nil ? "Envoi · "+String(p.outputWidth)+" × "+String(p.outputHeight) : lane.state):"Hors ligne").foregroundStyle(.secondary)
                ActionButton(s:s,i:2)
            }
            HStack {
                ProtocolChoice(p:$p,ready:s.snapshot.ndiReady)
                Picker("Source",selection:device){
                    Text("Choisir une caméra ou une carte").tag("")
                    if !p.camera.isEmpty && s.snapshot.cameras[p.camera]==nil {Text("Absente").tag(p.camera)}
                    ForEach(s.snapshot.cameras.keys.sorted(),id:\.self) { k in Text(s.snapshot.cameras[k] ?? k).tag(k) }
                }
                if p.proto=="OMT" {
                    Picker("Interface",selection:$p.ip){
                        if !s.snapshot.interfaces.contains(p.ip){Text("Choisir…").tag(p.ip)}
                        ForEach(s.snapshot.interfaces,id:\.self){Text($0).tag($0)}
                    }.frame(width:210)
                }
            }.disabled(locked)
            if s.snapshot.cameras[p.camera] != nil {
                HStack {
                    Picker("Définition et format",selection:profile) {
                        if selected==nil { Text("Profil absent").tag("") }
                        ForEach(profiles){m in Text(m.id).tag(m.id)}
                    }
                    let rates=selected?.rates ?? []
                    Picker("Cadence",selection:$p.fps) {
                        if !rates.contains(p.fps) {Text("Choisir…").tag(p.fps)}
                        ForEach(rates,id:\.self){r in
                            Text(r.formatted(.number.precision(.fractionLength(0...3)))+" i/s").tag(r)
                        }
                    }.frame(width:190)
                }.disabled(locked)
                if s.snapshot.videoOptions==true {
                    if s.snapshot.cameraVulkan==true || p.transform != nil {
                        HStack {
                            Picker("Traitement caméra",selection:$p.effect) {
                                Text("Direct").tag("direct")
                                Text("Vulkan · miroir horizontal").tag("mirror").disabled(!p.canProcess || s.snapshot.cameraVulkan != true)
                                Text("Vulkan · UHD vers 1080p").tag("hd").disabled(!p.canProcess || p.height != 2160 || s.snapshot.cameraVulkan != true)
                            }.frame(width:345).disabled(locked)
                            if !p.supportsCamera(s.snapshot) {
                                Text("Profil incompatible · choisir Direct").foregroundStyle(.orange)
                            } else if let proc=s.snapshot.videoStats?.processing, locked {
                                Text(proc.gpu+" · "+number(proc.meanMs)+" ms").foregroundStyle(.secondary)
                            } else if !p.canProcess {
                                Text("Vulkan requiert le 4:2:0 en HD ou UHD").foregroundStyle(.secondary)
                            }
                        }
                    }
                    VideoOptions(p:$p,locked:locked,stats:s.snapshot.videoStats,profiles:profiles)
                    if !p.supportsTCP(s.snapshot) {
                        Button("TCP adaptatif indisponible · revenir en automatique") {
                            p.tcpMode=nil
                        }.disabled(locked)
                    } else if s.snapshot.tcpPacing==true && p.supportsPacing {
                        Picker("Envoi TCP",selection:$p.tcpMode) {
                            Text("Automatique").tag(String?.none)
                            Text("Direct").tag(Optional("direct"))
                            if s.snapshot.tcpAdaptive == true {
                                Text("Adaptatif · selon le réseau").tag(Optional("adaptive"))
                            }
                            Text("Espacé · 32 Kio").tag(Optional("spread"))
                            Text("Espacé · 16 Kio").tag(Optional("balanced"))
                            Text("Espacé · 8 Kio").tag(Optional("paced"))
                        }.frame(width:300).disabled(locked)
                        .help("Répartit les écritures d’une image sur le réseau. Le réglage s’applique à cet envoi OMT et laisse le profil TCP de Windows inchangé.")
                    }
                } else if s.connected {
                    Text("Station antérieure à 0.5 · qualité fixe.").font(.caption).foregroundStyle(.secondary)
                }
                if let caps {
                    Text(caps.note).font(.caption).foregroundStyle(.secondary)
                    if caps.modes.isEmpty { Text("Profils de secours non vérifiés sur ce périphérique.").foregroundStyle(.orange) }
                    if !caps.validate(p) && selected != nil && !locked && !(p.settings ?? [:]).isEmpty {
                        Button("Réglages incompatibles · réinitialiser"){p.settings=nil}
                    }
                    if !caps.controls.isEmpty {
                        Divider()
                        CaptureAdjustments(s:s,p:$p,caps:caps).id(p.camera)
                    } else {Text("Aucun réglage d’image signalé par le pilote.").font(.caption)}
                } else if s.connected {
                    Text("Mettre à jour la station pour interroger le pilote de capture.").foregroundStyle(.orange)
                }
            }
            Text("La caméra reste publiée après fermeture du Mac. Tout abonné autorisé par le réseau peut la voir.")
                .foregroundStyle(.secondary).font(.caption).fixedSize(horizontal:false,vertical:true)
        }.panel()
    }
}
struct StationCard:View {
    @ObservedObject var s:Station
    @EnvironmentObject var f:Fleet
    var body:some View {
        VStack(alignment:.leading,spacing:13){
            HStack {
                Image(systemName:"cpu").font(.title2).foregroundStyle(accent)
                VStack(alignment:.leading){
                    Text(s.entry.name).font(.headline)
                    Text(s.entry.host).font(.callout).foregroundStyle(.secondary)
                }
                Status(s:s)
                Spacer()
                if !s.connected {
                    Button("Connecter"){f.editor=s.entry}.disabled(s.busy || s.updating)
                }
                Button("Ouvrir",systemImage:"chevron.right"){f.page=s.id.uuidString}
            }
            if s.connected {
                Health(data:s.snapshot)
                Divider()
                ForEach(0..<3,id:\.self){i in
                    let l=s.snapshot.lanes[i]
                    let p=s.entry.patches[i]
                    HStack {
                        Image(systemName:i==2 ? "video":"display").frame(width:19).foregroundStyle(l.active ? accent:.secondary)
                        Text(i==2 ? "Caméra" : (p.title.isEmpty ? p.display:p.title)).frame(width:112,alignment:.leading)
                        Text(p.proto).foregroundStyle(.secondary).font(.caption)
                        Text(i==2 ? (s.snapshot.cameras[p.camera] ?? "—") : (p.address.isEmpty ? "—":p.address))
                            .lineLimit(1).truncationMode(.middle)
                        Spacer()
                        Text(l.state).foregroundStyle(.secondary).font(.callout).lineLimit(1)
                        if i<2 && l.active && (l.dropped ?? 0)>0 {Text("Total · \(l.dropped ?? 0)").font(.caption)}
                        if i<2 || l.active { ActionButton(s:s,i:i) }
                    }
                }
            }
            if !s.alert.isEmpty {Text(s.alert).foregroundStyle(.orange).lineLimit(3).textSelection(.enabled)}
        }.panel()
    }
}
struct Settings:View {
    @ObservedObject var s:Station
    @State private var nic="eth0"
    @State private var method="auto"
    @State private var address=""
    @State private var gateway=""
    @State private var dns=""
    @State private var networkAlert=false
    @State private var updateAlert=false
    var body:some View {
        VStack(alignment:.leading,spacing:16){
            VStack(alignment:.leading,spacing:10){
                Label("Fonctionnement autonome",systemImage:"power").font(.headline)
                Text("Les flux en cours continuent si la régie quitte. Le rappel au démarrage concerne les réceptions, jamais la caméra.").foregroundStyle(.secondary)
                ForEach(Array((s.snapshot.startup ?? []).enumerated()),id:\.offset){_,r in
                    Text("\(r.display ?? "HDMI")   ·   \(r.protocol ?? "OMT")   ·   \(r.address ?? "—")").monospacedDigit()
                }
                HStack{
                    Button("Mémoriser les réceptions actives"){s.send(["op":"remember"])}
                        .disabled(!s.snapshot.lanes.prefix(2).contains{$0.active})
                    Button("Effacer le rappel"){s.send(["op":"clear"])}.disabled(s.snapshot.startup?.isEmpty != false)
                    Spacer()
                    Button("Afficher sur la station"){s.send(["op":"show"])}
                }
            }.panel()
            if s.entry.windows == true {
                VStack(alignment:.leading,spacing:10){
                    Label("Windows x64", systemImage:"desktopcomputer").font(.headline)
                    Text("Régler les écrans et le réseau dans Windows. Garder la station ouverte sur le bureau pour maintenir les flux.").foregroundStyle(.secondary)
                    ForEach(s.snapshot.screens,id:\.self){name in Text(name)}
                    ForEach((s.snapshot.network ?? [:]).keys.sorted(),id:\.self){k in
                        Text(k+"   ·   "+(s.snapshot.network?[k] ?? "")).textSelection(.enabled)
                    }
                }.panel()
            } else {
            VStack(alignment:.leading,spacing:10){
                Label("Sorties HDMI",systemImage:"display.2").font(.headline)
                ForEach((s.snapshot.modes ?? [:]).keys.sorted(),id:\.self){name in
                    HStack{
                        Text(name).frame(width:120,alignment:.leading)
                        Text(s.snapshot.modes?[name]?.first ?? "—").monospacedDigit()
                        Spacer()
                        Menu("Changer de mode"){
                            ForEach(s.snapshot.modes?[name] ?? [],id:\.self){mode in
                                Button(mode){s.send(["op":"mode","display":name,"mode":mode])}
                            }
                        }.frame(width:175).disabled(s.snapshot.confirming==true || s.snapshot.lanes.prefix(2).contains{$0.active})
                    }
                }
                if s.snapshot.confirming==true {
                    HStack{Text("Retour automatique après 25 s").foregroundStyle(.orange)
                        Button("Conserver"){s.send(["op":"confirm"])}.buttonStyle(.borderedProminent)
                        Button("Annuler"){s.send(["op":"undo"])}
                    }
                } else {Text("Arrêter les réceptions avant toute modification. Mode valable pour la session graphique.").foregroundStyle(.secondary)}
            }.panel()
            VStack(alignment:.leading,spacing:10){
                Label("Réseau Ethernet",systemImage:"network").font(.headline)
                ForEach((s.snapshot.network ?? [:]).keys.sorted(),id:\.self){k in
                    Text(k+"   ·   "+(s.snapshot.network?[k] ?? "")).textSelection(.enabled)
                }
                HStack{
                    Picker("Interface",selection:$nic) {
                        ForEach((s.snapshot.network ?? [:]).keys.sorted().filter{$0.hasPrefix("en") || $0.hasPrefix("eth")},id:\.self){Text($0).tag($0)}
                    }.frame(width:160)
                    Picker("IPv4",selection:$method){
                        Text("DHCP").tag("auto");Text("Manuel").tag("manual")
                    }.pickerStyle(.segmented).frame(width:220)
                    Spacer()
                    Button("Enregistrer le profil…"){networkAlert=true}.disabled(s.snapshot.network?[nic]==nil)
                }
                if method=="manual" {
                    HStack{ TextField("IPv4 / préfixe",text:$address);TextField("Passerelle",text:$gateway);TextField("DNS",text:$dns) }
                }
                Text("La modification prendra effet à la prochaine connexion de l’interface.").foregroundStyle(.secondary)
            }.panel().alert("Modifier la configuration Ethernet de "+s.entry.name+" ?",isPresented:$networkAlert){
                Button("Annuler",role:.cancel){}
                Button("Enregistrer",role:.destructive){s.send(["op":"network","nic":nic,"method":method,"address":address,"gateway":gateway,"dns":dns])}
            }message:{Text("Une adresse ou une passerelle incorrecte peut empêcher la reconnexion. Vérifiez le réseau du Pi avant de valider.")}
            let canUpdate = Bundle.main.url(forResource:"station",withExtension:"tar") != nil
            HStack{
                VStack(alignment:.leading){
                    Text("Arborescence sur le Pi   ·   "+(s.snapshot.version ?? "—")).font(.headline)
                    Text(canUpdate ? "Réinstaller les sources de la station livrées avec cette régie." : "Aucune mise à jour intégrée à cette régie expérimentale.").foregroundStyle(.secondary)
                }
                Spacer()
                Button("Mettre à jour…"){updateAlert=true}.disabled(!canUpdate || s.anyActive || s.snapshot.confirming==true)
            }.panel().alert("Mettre à jour la station ?",isPresented:$updateAlert){
                Button("Annuler",role:.cancel){}
                Button("Mettre à jour"){s.update()}
            }message:{Text("Cette opération remplace les fichiers du lecteur et redémarre le service du Pi. Les réglages sont conservés.")}
            }
        }.disabled(!s.connected)
    }
}
struct StationView:View {
    @ObservedObject var s:Station
    @State private var settings=false
    let edit:()->Void
    private var desktop:URL? {
        guard s.entry.uid.range(of:"^[0-9a-f]{32}$",options:.regularExpression) != nil else{return nil}
        let url=FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/Bureaux LAN")
            .appendingPathComponent(s.entry.uid+".bureau")
        return FileManager.default.fileExists(atPath:url.path) ? url : nil
    }
    var body:some View {
        Header(title:s.entry.name,subtitle:s.entry.target){ HStack{
            Status(s:s)
            if let desktop {
                Button("Voir l’écran",systemImage:"desktopcomputer") {
                    NSWorkspace.shared.open([desktop],withApplicationAt:URL(fileURLWithPath:"/Applications/Bureaux LAN.app"),
                                            configuration:NSWorkspace.OpenConfiguration()) { _,error in
                        if let error {DispatchQueue.main.async {s.alert=error.localizedDescription}}
                    }
                }
            }
            Button("Modifier",systemImage:"pencil",action:edit).labelStyle(.iconOnly)
            Button(s.waiting ? "Annuler la reconnexion" : (s.connected || s.busy ? "Déconnecter":"Connecter")){
                if s.connected || s.busy || s.waiting {s.disconnect()} else {edit()}
            }.disabled(s.updating)
        }}
        if !s.alert.isEmpty {
            HStack{Text(s.alert).textSelection(.enabled); Spacer(); Button("Fermer",systemImage:"xmark"){s.alert=""}.labelStyle(.iconOnly)}
                .foregroundStyle(.orange).panel()
        }
        if s.connected {
            Health(data:s.snapshot).panel()
            NetworkPanel(host:s.entry.host,snapshot:s.snapshot).id(s.id).panel()
        }
        HStack{
            Picker("Page",selection:$settings){Text("Flux vidéo").tag(false); Text("Réglages").tag(true)}
                .labelsHidden().pickerStyle(.segmented).frame(width:280)
            Spacer()
            if s.connected {
                Text("\(s.snapshot.sources.count) OMT    \(s.snapshot.ndi.count) NDI").foregroundStyle(.secondary)
                Button("Actualiser",systemImage:"arrow.clockwise"){s.send(["op":"refresh"])}
            }
        }
        if settings {Settings(s:s)}
        else {
            ForEach(0..<2,id:\.self){i in InputRow(s:s,p:$s.entry.patches[i],i:i)}
            CameraRow(s:s,p:$s.entry.patches[2])
        }
    }
}
