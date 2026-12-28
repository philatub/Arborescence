import SwiftUI
import AppKit

struct EditStation:View {
    @EnvironmentObject var f:Fleet
    @Environment(\.dismiss) var dismiss
    @State var e:Entry
    @State private var remove=false
    @State private var password=""
    @FocusState private var focusPassword:Bool
    var existing:Station? {f.stations.first{$0.id==e.id}}
    var duplicate:Bool { f.stations.contains{ $0.id != e.id && ($0.entry.host==e.host || (!e.uid.isEmpty && e.uid==$0.entry.uid)) } }
    var body:some View {
        VStack(alignment:.leading,spacing:18){
            Text(existing==nil ? "Ajouter une station":(existing?.connected==true ? "Modifier la station":"Connexion SSH")).font(.title2.bold())
            Grid(alignment:.leading,horizontalSpacing:12,verticalSpacing:10){
                GridRow{Text("Nom en régie");TextField("Pi 01 · Jardin",text:$e.name)}
                GridRow{Text("Adresse ou hôte");TextField("raspberrypi.local",text:$e.host)}
                GridRow{
                    Text("Système")
                    Picker("Système",selection:Binding(get:{e.windows == true},set:{e.windows=$0})){
                        Text("Raspberry Pi").tag(false)
                        Text("Windows x64").tag(true)
                    }.labelsHidden().pickerStyle(.segmented).disabled(existing?.connected==true)
                }
                GridRow{Text("Compte SSH");TextField("Utilisateur",text:$e.user)}
                if existing?.connected != true || existing?.entry.target != e.target {
                    GridRow{Text("Mot de passe");SecureField("Facultatif avec une clé SSH",text:$password).focused($focusPassword)}
                }
            }
            if let found=f.found.values.first(where:{$0.id==e.uid}),found.host != e.host {
                Button("Adopter l’adresse annoncée · "+found.host){e.host=found.host}
            }
            Toggle("Connexion SSH au lancement et après une coupure",isOn:$e.auto)
            Text("Le mot de passe sert uniquement à cette connexion. Il n’est pas enregistré sur le Mac.").font(.callout).foregroundStyle(.secondary)
            if duplicate {Text("Cette station est déjà enregistrée.").foregroundStyle(.orange)}
            HStack{
                if existing != nil {
                    Button("Oublier…",role:.destructive){remove=true}
                }
                Spacer()
                Button("Annuler"){dismiss()}.keyboardShortcut(.cancelAction)
                Button(existing==nil ? "Ajouter et connecter":(existing?.connected==true ? "Enregistrer":"Connecter")) {
                    let s:Station
                    if let old=existing {
                        if old.entry.target != e.target || old.busy || old.waiting {old.disconnect()}
                        e.patches=old.entry.patches
                        old.entry=e;s=old
                    } else {s=f.register(e)}
                    f.page=s.id.uuidString; f.save(); dismiss()
                    if !s.connected {s.connect(true,password:password)};password=""
                }.keyboardShortcut(.defaultAction).disabled(!e.valid || duplicate)
            }
        }.frame(width:430).padding(25).onAppear {focusPassword=existing != nil && existing?.connected != true}
        .alert("Oublier cette station ?",isPresented:$remove){
            Button("Annuler",role:.cancel){}
            Button("Oublier",role:.destructive){
                existing?.disconnect()
                f.stations.removeAll{$0.id==e.id};f.page="overview";f.save();dismiss()
            }
        }message:{Text("Les flux en cours sur la station continueront.")}
    }
}
struct Routing:View {
    @EnvironmentObject var f:Fleet
    @State private var stop=false
    var body:some View {
        Header(title:"Matrice de routage",subtitle:"Une source par sortie · le rappel laisse les voies actives intactes"){
            Button("Lancer les réceptions",systemImage:"play.fill"){
                for s in f.online {for i in 0..<2 where s.canStart(i){s.start(i)}}
            }.buttonStyle(.borderedProminent).disabled(!f.online.contains{$0.canStart(0) || $0.canStart(1)})
            Button("Arrêter…"){ stop=true }.disabled(!f.online.contains{$0.snapshot.lanes.prefix(2).contains{$0.active}})
        }.alert("Arrêter les réceptions des stations connectées ?",isPresented:$stop){
            Button("Annuler",role:.cancel){}
            Button("Arrêter les réceptions",role:.destructive){
                for s in f.online {for i in 0..<2 where s.snapshot.lanes[i].active {s.stop(i)}}
            }
        }
        ForEach(f.stations){s in StationRows(s:s)}
    }
}
struct StationRows:View {
    @ObservedObject var s:Station
    var body:some View {
        ForEach(0..<2,id:\.self){ i in InputRow(s:s,p:$s.entry.patches[i],i:i,compact:true)}
    }
}
struct Sources:View {
    @EnvironmentObject var f:Fleet
    var body:some View {
        Header(title:"Sources vidéo",subtitle:"Annonces OMT et NDI visibles depuis chaque station"){
            Button("Actualiser",systemImage:"arrow.clockwise"){f.online.forEach{$0.send(["op":"refresh"])}}
        }
        ForEach(f.online){ s in
            VStack(alignment:.leading,spacing:12) {
                Text(s.entry.name).font(.headline)
                let snap=s.snapshot
                if snap.sources.isEmpty && snap.ndi.isEmpty { Text("Aucune source annoncée. Une adresse OMT peut être saisie dans la matrice.").foregroundStyle(.secondary) }
                ForEach(snap.sources.keys.sorted(),id:\.self){ k in
                    SourceLine(s:s,proto:"OMT",address:k,label:snap.sources[k] ?? k)
                }
                ForEach(snap.ndi,id:\.self){k in SourceLine(s:s,proto:"NDI",address:k,label:k)}
                if !snap.ndiReady {Text("NDI indisponible sur cette station").foregroundStyle(.orange)}
            }.panel()
        }
    }
}
struct SourceLine:View {
    @ObservedObject var s:Station
    @EnvironmentObject var f:Fleet
    let proto,address,label:String
    var body:some View {
        HStack{
            Text(proto).eyebrow()
            Text(label)
            if proto=="OMT" {Text(address).foregroundStyle(.secondary)}
            Spacer()
            ForEach(0..<2,id:\.self){i in
                Button("Affecter à \(i+1)"){
                    var p=s.entry.patches[i]
                    p.address=address;p.proto=proto
                    if proto=="NDI"{p.sync=false}
                    s.entry.patches[i]=p;f.page="matrix";f.save()
                }.disabled(s.snapshot.lanes[i].active)
            }
        }
    }
}
struct SyncPage:View {
    @EnvironmentObject var f:Fleet
    var body:some View {
        Header(title:"Synchronisation",subtitle:"Réserve OMT et NDI · fixe ou adaptative"){EmptyView()}
        Text("En mode adaptatif, chaque sortie ajuste sa réserve de 1 à 6 images. Pour caler plusieurs sorties sur une source Arborescence horodatée, choisir la même réserve fixe de 1, 2 ou 4 images et activer Horloge OMT. Arrêter la voie avant de modifier son réglage.").foregroundStyle(.secondary)
        ForEach(f.stations){s in SyncStation(s:s)}
    }
}
struct SyncStation:View {
    @ObservedObject var s:Station
    var body:some View {
        VStack(alignment:.leading,spacing:14){
            HStack{Text(s.entry.name).font(.headline);Spacer();Status(s:s)}
            ForEach(0..<2,id:\.self){ i in
                let l=s.snapshot.lanes[i], p=s.entry.patches[i]
                HStack{
                    Text(p.display.isEmpty ? "Voie \(i+1)":p.display).frame(width:106,alignment:.leading)
                    Text(p.proto).foregroundStyle(.secondary)
                    LatencyPicker(adaptive:s.snapshot.adaptivePlayout==true,p:$s.entry.patches[i]).disabled(l.active && s.connected)
                    Toggle("Horloge OMT",isOn:$s.entry.patches[i].sync).disabled(p.proto != "OMT" || p.reserve==0 || p.reserve==6 || (l.active && s.connected))
                    Spacer()
                    if s.connected && l.active {
                        Text("\(l.frames ?? 0) présentées · \(l.dropped ?? 0) écartées").font(.callout)
                    }
                    Text(s.connected && s.snapshot.phase?[p.display] != nil ? "+"+number(s.snapshot.phase?[p.display])+" ms":"—").frame(width:90)
                }
            }
        }.panel()
    }
}
struct Scenes:View {
    @EnvironmentObject var f:Fleet
    @State private var name=""
    @State private var remove=""
    var body:some View {
        Header(title:"Configurations",subtitle:"Mémoriser les affectations, les réglages vidéo et les noms de projecteurs sur ce Mac"){EmptyView()}
        HStack {
            TextField("Nom de la configuration",text:$name).textFieldStyle(.roundedBorder)
            Button("Enregistrer",systemImage:"plus"){f.remember(name);name=""}
                .disabled(name.trimmingCharacters(in:.whitespaces).isEmpty || f.stations.isEmpty || f.scenes.contains{$0.name==name})
        }.panel()
        Text("Rappeler prépare les voies libres. Aucun flux ni aucune caméra ne démarre automatiquement.").foregroundStyle(.secondary)
        ForEach(f.scenes,id:\.name){scene in
            HStack{
                Text(scene.name).font(.headline)
                Text("\(scene.patches.count) station(s)").foregroundStyle(.secondary)
                Spacer()
                Button("Rappeler"){f.recall(scene);f.page="matrix"}
                Button("Supprimer",systemImage:"trash"){remove=scene.name}.labelStyle(.iconOnly)
            }.panel()
        }
        .alert("Supprimer cette configuration ?",isPresented:Binding(get:{!remove.isEmpty},set:{if !$0 {remove=""}})){
            Button("Annuler",role:.cancel){}
            Button("Supprimer",role:.destructive){f.scenes.removeAll{$0.name==remove};f.save();remove=""}
        }
    }
}

struct Dashboard:View {
    let monitor:Monitor
    @EnvironmentObject var f:Fleet
    var nav:[(String,String,String)] {[
        ("overview","Vue générale","rectangle.grid.2x2"),
        ("multiview","Multiview","rectangle.split.2x1"),
        ("sources","Sources vidéo","dot.radiowaves.left.and.right"),
        ("matrix","Matrice de routage","arrow.triangle.branch"),
        ("sync","Synchronisation","waveform.path.ecg"),
        ("scenes","Configurations","square.stack.3d.up")
    ]}
    func add(_ found:Found?=nil) {
        f.editor=Entry(name:found?.name ?? "",host:found?.host ?? "",user:NSUserName(),uid:found?.id ?? "",windows:found?.windows)
    }
    var sidebar:some View {
        VStack(alignment:.leading,spacing:0) {
            HStack(spacing:10){
                Image(systemName:"point.3.connected.trianglepath.dotted").font(.title).foregroundStyle(accent)
                Text("Arborescence").font(.system(size:18,weight:.semibold))
            }.padding(.horizontal,18).padding(.vertical,20)
            ScrollView {
                VStack(alignment:.leading,spacing:4) {
                    ForEach(nav,id:\.0){ row in
                        Button{f.page=row.0}label:{
                            Label(row.1,systemImage:row.2).frame(maxWidth:.infinity,alignment:.leading)
                                .padding(.horizontal,12).padding(.vertical,9).contentShape(Rectangle())
                        }.buttonStyle(.plain).background(f.page==row.0 ? accent.opacity(0.18):.clear,in:RoundedRectangle(cornerRadius:8))
                    }
                    HStack{
                        Text("STATIONS").eyebrow();Spacer()
                        Button("Ajouter une station",systemImage:"plus"){add()}.labelStyle(.iconOnly).buttonStyle(.plain)
                    }.padding(.horizontal,10).padding(.top,22).padding(.bottom,5)
                    ForEach(f.stations){s in
                        Button{f.page=s.id.uuidString}label:{
                            HStack(spacing:10){
                                Circle().fill(s.connected ? Color.green : (s.busy || s.updating ? .orange:.secondary)).frame(width:8,height:8)
                                VStack(alignment:.leading,spacing:3){
                                    Text(s.entry.name).font(.system(size:13,weight:.medium)).lineLimit(1)
                                    Text(s.connected ? s.entry.host:s.online).font(.caption).foregroundStyle(.secondary)
                                };Spacer()
                                if s.connected {Text("\(s.snapshot.lanes.prefix(2).filter{$0.active}.count)/2").font(.caption).monospacedDigit()}
                            }.padding(10).contentShape(Rectangle())
                        }.buttonStyle(.plain).background(f.page==s.id.uuidString ? accent.opacity(0.18):.clear,in:RoundedRectangle(cornerRadius:8))
                            .contextMenu {Button("Modifier…"){f.editor=s.entry};Button(s.connected ? "Déconnecter":"Connecter"){if s.connected {s.disconnect()}else{f.editor=s.entry}}}
                    }
                    if !f.nearby.isEmpty {
                        Text("DÉCOUVERTES").eyebrow().padding(.top,18).padding(.leading,10)
                        ForEach(f.nearby){n in
                            Button{add(n)}label:{
                                Label(n.name,systemImage:"plus.circle").frame(maxWidth:.infinity,alignment:.leading)
                                    .padding(10)
                            }.buttonStyle(.plain).help(n.host)
                        }
                    }
                }.padding(.horizontal,10)
            }
            Divider()
            VStack(alignment:.leading,spacing:10) {
                Label("Bonjour · \(f.found.count) détectée(s)",systemImage:"antenna.radiowaves.left.and.right").foregroundStyle(.secondary).font(.caption)
                Button("Ajouter une station",systemImage:"plus"){add()}.buttonStyle(.plain)
            }.padding(17)
        }.frame(width:225).background(.bar)
    }
    @ViewBuilder var overview:some View {
        Header(title:"Vue générale",subtitle:"\(f.online.count) sur \(f.stations.count) en ligne   ·   \(f.online.reduce(0){$0+$1.snapshot.screens.count}) écrans"){
            Button("Actualiser",systemImage:"arrow.clockwise"){f.online.forEach{$0.send(["op":"refresh"])}}
        }
        HStack(spacing:18) {
            Metric(name:"RÉCEPTIONS ACTIVES",value:String(f.online.reduce(0){$0+$1.snapshot.lanes.prefix(2).filter{$0.active}.count}))
            Metric(name:"CAMÉRAS PUBLIÉES",value:String(f.online.filter{$0.snapshot.lanes[2].active}.count))
            Metric(name:"RÉCEPTION TOTALE",value:number(f.online.reduce(0){$0+($1.snapshot.rx ?? 0)})+" Mbit/s")
            Metric(name:"ÉMISSION TOTALE",value:number(f.online.reduce(0){$0+($1.snapshot.tx ?? 0)})+" Mbit/s")
        }.panel()
        ForEach(f.stations){s in StationCard(s:s)}
        if !f.nearby.isEmpty {
            Text("STATIONS TROUVÉES SUR LE RÉSEAU").eyebrow().padding(.top,12)
            ForEach(f.nearby){n in
                HStack{Image(systemName:"cpu");Text(n.name).font(.headline);Text(n.host).foregroundStyle(.secondary)
                    Spacer();Button("Ajouter…"){add(n)}}.panel()
            }
        } else if f.stations.isEmpty {
            ContentUnavailableView("Recherche des stations",systemImage:"network",description:Text("Les stations Raspberry Pi et Windows annoncées sur le réseau apparaissent ici."))
            Button("Ajouter par adresse IP"){add()}.buttonStyle(.borderedProminent)
        }
    }
    var body:some View {
        HStack(spacing:0){
            sidebar
            Divider()
            VStack(spacing:0) {
                ScrollView {
                    VStack(alignment:.leading,spacing:14){
                        if !f.warning.isEmpty { Text(f.warning).foregroundStyle(.orange) }
                        switch f.page {
                        case "multiview":MultiviewPage(monitor:monitor)
                        case "sources":Sources()
                        case "matrix":Routing()
                        case "sync":SyncPage()
                        case "scenes":Scenes()
                        default:
                            if let s=f.current {StationView(s:s){f.editor=s.entry}.id(s.id)}
                            else {overview}
                        }
                    }.frame(maxWidth:.infinity,alignment:.leading).padding(24)
                }.id(f.page)
                Divider()
                HStack{
                    Label("Les flux actifs restent sur les stations quand la régie quitte.",systemImage:"link")
                    Spacer(); Text("Arborescence   "+(Bundle.main.object(forInfoDictionaryKey:"CFBundleShortVersionString") as? String ?? "—"))
                }.font(.caption).foregroundStyle(.secondary).padding(.horizontal,22).padding(.vertical,10)
            }
        }.frame(minWidth:1030,minHeight:620).tint(accent)
            .sheet(item:$f.editor){e in EditStation(e:e).environmentObject(f)}
    }
}
