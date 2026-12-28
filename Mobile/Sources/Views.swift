import SwiftUI

@main struct RemoteApp: App {
  @State private var desk = Desk()
  @Environment(\.scenePhase) private var phase
  var body: some Scene {
    WindowGroup {
      Console(desk: desk).tint(.mint).preferredColorScheme(.dark)
        .task(id: phase) {
          while !Task.isCancelled {
            if phase == .active && !desk.demo { desk.clients.forEach { $0.tick() } }
            try? await Task.sleep(for: .seconds(2))
          }
        }
        .onChange(of: phase, initial: true) { _, v in
          if v == .background { desk.suspend() }
          if v == .active { desk.activate() }
        }
    }
  }
}

private let sea = Color(red: 0.034, green: 0.076, blue: 0.105)
private let panel = Color(red: 0.075, green: 0.135, blue: 0.17)
extension View {
  func surface() -> some View {
    scrollContentBackground(.hidden).background(sea)
  }
  func instrument() -> some View {
    padding(16).frame(maxWidth: .infinity, alignment: .leading)
      .background(panel, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
  }
  func input() -> some View { textInputAutocapitalization(.never).autocorrectionDisabled() }
}
private func rate(_ n: Double?) -> String {
  n?.formatted(.number.precision(.fractionLength(0...1))) ?? "—"
}
private func platform(_ windows: Bool) -> String { windows ? "Windows" : "Raspberry Pi" }

struct Console: View {
  @Bindable var desk: Desk
  @State private var draft: Entry?
  @State private var preferred = NavigationSplitViewColumn.sidebar
  var body: some View {
    NavigationSplitView(preferredCompactColumn: $preferred) {
      List(selection: $desk.selected) {
        Section {
          HStack {
            Image(systemName: "point.3.connected.trianglepath.dotted").font(.title)
            VStack(alignment: .leading, spacing: 4) {
              Text(desk.demo ? "Démonstration" : "Régie mobile").font(.headline)
              Text("\(desk.visible.filter(\.online).count) / \(desk.visible.count) en ligne").font(
                .caption.monospacedDigit())
            }
          }.foregroundStyle(.mint)
        }.listRowBackground(panel)
        if !desk.visible.isEmpty {
          Section("Stations") {
            ForEach(desk.visible) { c in
              NavigationLink(value: c.id) {
                VStack(alignment: .leading, spacing: 7) {
                  Text(c.entry.name).font(.headline)
                  HStack {
                    Circle().fill(c.online ? Color.mint : .secondary).frame(width: 8, height: 8)
                    Text(c.state.rawValue)
                    if c.online {
                      Text("·  \(c.snapshot.lanes.filter(\.active).count) / 3 actives")
                    }
                  }.font(.caption)
                }.padding(.vertical, 4)
              }
            }
          }.listRowBackground(panel)
        }
        if !desk.demo {
          Section("Sur le réseau") {
            ForEach(desk.nearby) { f in
              Button {
                draft = Entry(name: f.name, host: f.host, user: "", uid: f.id, windows: f.windows)
              } label: {
                HStack {
                  Image(systemName: f.windows ? "desktopcomputer" : "cpu")
                  VStack(alignment: .leading) {
                    Text(f.name).font(.headline)
                    Text(platform(f.windows) + " · " + f.host).font(.caption).foregroundStyle(
                      .secondary)
                  }
                  Spacer()
                  Image(systemName: "plus.circle")
                }.padding(.vertical, 4)
              }
            }
            if desk.nearby.isEmpty {
              Text(
                desk.problem.isEmpty
                  ? "Aucune autre station détectée. Vérifier le Wi-Fi et l’accès au réseau local."
                  : desk.problem
              ).font(.callout).foregroundStyle(.secondary)
            }
            Button("Ajouter par adresse", systemImage: "plus") {
              draft = Entry(name: "", host: "", user: "")
            }
          }.listRowBackground(panel)
        }
        Section {
          Button(
            desk.demo ? "Quitter la démonstration" : "Essayer la démonstration",
            systemImage: desk.demo ? "xmark.circle" : "play.circle"
          ) { desk.setDemo(!desk.demo) }
        } footer: {
          Text(
            desk.demo
              ? "Stations simulées. Les commandes de démonstration restent sur cet appareil."
              : "Les flux restent sur les stations, même si vous fermez la télécommande.")
        }.listRowBackground(panel)
      }.listStyle(.insetGrouped).surface().navigationTitle("Arborescence")
        .sheet(item: $draft) { item in
          NewStation(entry: item) { new in
            desk.add(new)
            preferred = .detail
          }
        }
    } detail: {
      if let c = desk.visible.first(where: { $0.id == desk.selected }) {
        StationView(
          c: c,
          forget: {
            desk.forget(c)
            preferred = .sidebar
          }
        ).id(c.id)
      } else {
        ContentUnavailableView(
          "Choisir une station", systemImage: "switch.2",
          description: Text("Pilotez les deux réceptions et la caméra depuis cette régie.")
        )
        .frame(maxWidth: .infinity, maxHeight: .infinity).background(sea)
      }
    }.navigationSplitViewStyle(.balanced)
      .onAppear { if desk.selected != nil { preferred = .detail } }
  }
}
struct NewStation: View {
  @State var entry: Entry
  var add: (Entry) -> Void
  @Environment(\.dismiss) var dismiss
  var body: some View {
    NavigationStack {
      Form {
        Section("Station") {
          TextField("Nom de la station", text: $entry.name)
          TextField("Adresse IP ou nom .local", text: $entry.host).input().keyboardType(.URL)
          Picker(
            "Système",
            selection: Binding(get: { entry.windows == true }, set: { entry.windows = $0 })
          ) {
            Text("Raspberry Pi").tag(false)
            Text("Windows").tag(true)
          }
        }
        Section {
          TextField("Compte utilisateur", text: $entry.user).input().textContentType(.username)
        } header: {
          Text("Connexion SSH")
        } footer: {
          Text(
            "Utilisez le compte de la station. Son empreinte SSH sera présentée avant la saisie du mot de passe."
          )
        }
      }.navigationTitle("Ajouter une station").navigationBarTitleDisplayMode(.inline)
        .toolbar {
          ToolbarItem(placement: .cancellationAction) { Button("Annuler") { dismiss() } }
          ToolbarItem(placement: .confirmationAction) {
            Button("Vérifier") {
              dismiss()
              add(entry)
            }.disabled(!entry.valid)
          }
        }
    }
  }
}

struct Access: View {
  @Bindable var c: Client
  @State private var secret = ""
  @State private var remember = false
  var body: some View {
    VStack(alignment: .leading, spacing: 16) {
      Label(c.state.rawValue, systemImage: "lock.shield").font(.title2.bold())
      Text(c.entry.target).font(.body.monospaced()).textSelection(.enabled)
      switch c.state {
      case .verify:
        Text(
          "Comparer cette empreinte avec celle de la station sur un appareil de confiance avant de l’accepter."
        )
        Text(c.candidate).font(.footnote.monospaced()).textSelection(.enabled)
        Button("Empreinte vérifiée") { c.acceptKey() }.buttonStyle(.borderedProminent)
        Button("Annuler", role: .cancel) { c.close() }
      case .login:
        SecureField("Mot de passe SSH", text: $secret).textContentType(.password).textFieldStyle(
          .roundedBorder)
        Toggle("Mémoriser sur cet appareil", isOn: $remember)
        Text(
          "Le trousseau permet la reconnexion automatique. Utiliser le mot de passe du compte, jamais le code PIN Windows."
        ).font(.footnote).foregroundStyle(.secondary)
        Button("Connecter") {
          c.connect(password: secret, remember: remember)
          secret = ""
        }.buttonStyle(.borderedProminent).disabled(secret.isEmpty)
      case .connecting, .reconnect:
        ProgressView()
        Button("Annuler") {
          c.profile.entry.auto = false
          c.close()
          c.save()
        }
      case .mismatch:
        Text(
          "Pour recommencer, retirer la station de cette télécommande puis vérifier sa nouvelle empreinte."
        )
      default:
        Button(c.profile.pin.isEmpty ? "Vérifier la station" : "Connexion SSH") {
          c.profile.entry.auto = true
          c.connect()
        }.buttonStyle(.borderedProminent)
      }
    }.instrument()
  }
}
struct StationView: View {
  @Bindable var c: Client
  let forget: () -> Void
  @State private var lane = 0
  @State private var confirm = ""
  var body: some View {
    ScrollView {
      VStack(alignment: .leading, spacing: 16) {
        if c.demo {
          Label("Démonstration · commandes simulées", systemImage: "play.circle").foregroundStyle(
            .orange)
        }
        if !c.message.isEmpty {
          HStack {
            Text(c.message)
            Spacer()
            Button("Fermer", systemImage: "xmark") { c.message = "" }.labelStyle(.iconOnly)
          }
          .foregroundStyle(.orange).instrument()
        }
        if c.online {
          Dashboard(c: c, lane: $lane)
          Picker("Voie", selection: $lane) {
            Text("RX 1").tag(0)
            Text("RX 2").tag(1)
            Text("SEND").tag(2)
          }.pickerStyle(.segmented).controlSize(.large)
          RoutePanel(c: c, i: lane, patch: $c.patches[lane]).id(lane)
          if !c.demo { MobileNetwork(client:c).instrument() }
          DisclosureGroup("Démarrage autonome") {
            VStack(alignment: .leading, spacing: 10) {
              Text("Réceptions mémorisées sur la station · \(c.snapshot.startup?.count ?? 0)").font(
                .subheadline)
              Text("La capture ne démarre jamais par cette commande.").font(.footnote)
                .foregroundStyle(.secondary)
              Button("Mémoriser les réceptions actives") { confirm = "remember" }
                .disabled(!c.snapshot.lanes.prefix(2).contains(where: { $0.active }))
              Button("Effacer le rappel", role: .destructive) { confirm = "clear" }.disabled(
                c.snapshot.startup?.isEmpty != false)
            }.padding(.top, 10)
          }.instrument().disabled(c.pending)
        } else {
          Access(c: c)
        }
        if !c.demo {
          DisclosureGroup("Connexion et station") {
            VStack(alignment: .leading, spacing: 14) {
              Text(c.entry.target).textSelection(.enabled)
              if !c.profile.pin.isEmpty {
                Text(c.profile.pin).font(.caption.monospaced()).textSelection(.enabled)
              }
              if c.online {
                Button("Déconnecter la télécommande") {
                  c.profile.entry.auto = false
                  c.close()
                  c.save()
                }
              }
              Button("Retirer de cet appareil", role: .destructive) { confirm = "forget" }
            }.padding(.top, 10)
          }.instrument()
        }
      }.frame(maxWidth: 840).padding()
    }.background(sea).scrollDismissesKeyboard(.interactively)
      .onAppear { if c.demo && c.entry.windows == true { lane = 2 } }
      .navigationTitle(c.entry.name).navigationBarTitleDisplayMode(.inline)
      .toolbar {
        if c.online {
          Button("Actualiser les sources", systemImage: "arrow.clockwise") {
            c.command(["op": "refresh"])
          }.disabled(c.pending)
        }
      }
      .confirmationDialog(
        "Confirmer cette action",
        isPresented: Binding(get: { !confirm.isEmpty }, set: { if !$0 { confirm = "" } }),
        titleVisibility: .visible
      ) {
        let op = confirm
        Button(
          op == "forget"
            ? "Retirer la station et son identifiant local"
            : op == "clear" ? "Effacer le rappel autonome" : "Remplacer le rappel autonome",
          role: .destructive
        ) {
          if op == "forget" { forget() } else { c.command(["op": op]) }
        }
      }
  }
}
private struct MobileNetwork: View {
  let client: Client
  var body: some View {
    NetworkPanel(host: client.entry.host, snapshot: client.telemetry)
  }
}

struct Dashboard: View {
  let c: Client
  @Binding var lane: Int
  var body: some View {
    VStack(alignment: .leading, spacing: 14) {
      HStack {
        Label("En ligne", systemImage: "checkmark.circle.fill").foregroundStyle(.mint)
        Spacer()
        Text(platform(c.entry.windows == true) + " · " + (c.snapshot.version ?? "—"))
          .foregroundStyle(.secondary)
      }.font(.subheadline)
      StationMeters(c: c)
      ForEach(0..<3, id: \.self) { i in
        let l = c.snapshot.lanes[i]
        Button {
          lane = i
        } label: {
          HStack {
            Image(systemName: i == 2 ? "video" : "display").frame(width: 22)
            Text(i == 2 ? "Caméra" : "Sortie \(i+1)")
            Spacer()
            Text(l.active ? c.patches[i].proto + " · Active" : "Arrêtée").font(.caption.bold())
              .foregroundStyle(l.active ? Color.mint : .secondary)
            Image(systemName: "chevron.right").font(.caption)
          }.frame(minHeight: 32).contentShape(Rectangle())
        }.buttonStyle(.plain)
      }
    }.instrument()
  }
}

private struct StationMeters: View {
  let c: Client
  var body: some View {
    HStack {
      metric("CPU", c.telemetry.cpu, "%")
      Divider()
      metric("Reçu", c.telemetry.rx, "Mbit/s")
      Divider()
      metric("Émis", c.telemetry.tx, "Mbit/s")
    }
  }
  func metric(_ key: String, _ n: Double?, _ unit: String) -> some View {
    VStack(alignment: .leading, spacing: 3) {
      Text(key).font(.caption).foregroundStyle(.secondary)
      Text(rate(n)).font(.title3.bold().monospacedDigit()).lineLimit(1).minimumScaleFactor(0.7)
      Text(unit).font(.caption2).foregroundStyle(.secondary)
    }.frame(maxWidth: .infinity, alignment: .leading)
  }
}

struct RoutePanel: View {
  let c: Client
  let i: Int
  @Binding var patch: Patch
  @State private var stop = false
  var live: Bool { c.snapshot.lanes[i].active }
  var busy: Bool { c.actionLane == i + 1 }
  var actionText: String {
    if busy { return c.action == "stop" ? "Arrêt en cours…" : "Démarrage…" }
    if live { return i == 2 ? "Arrêter l’émission" : "Arrêter la réception" }
    return i == 2 ? "Émettre" : "Recevoir"
  }
  var body: some View {
    VStack(alignment: .leading, spacing: 16) {
      Label(
        i == 2 ? "Capture et émission" : "Réception \(i+1)",
        systemImage: i == 2 ? "video" : "display"
      ).font(.headline)
      Button {
        if live { stop = true } else { c.start(i) }
      } label: {
        Label(actionText, systemImage: busy ? "hourglass" : live ? "stop.fill" : "play.fill")
          .frame(maxWidth: .infinity, minHeight: 26)
      }
      .buttonStyle(.borderedProminent)
      .controlSize(.large)
      .tint(live ? Color(red: 0.75, green: 0.11, blue: 0.16) : .mint)
      .foregroundStyle(live ? Color.white : sea)
      .disabled(live ? c.pending : !c.allowed(i))
      .accessibilityIdentifier("lane-action-\(i+1)")
      LaneStatus(c: c, i: i)
      if live {
        LabeledContent("Protocole", value: patch.proto)
        if i < 2 {
          LabeledContent("Source", value: c.snapshot.sources[patch.address] ?? patch.address)
          LabeledContent("Écran", value: patch.display)
          if let _ = c.telemetry.lanes[i].renderer {
            LabeledContent("Rendu", value: c.telemetry.lanes[i].engineLabel)
          }
          LabeledContent("Affichage", value: patch.full ? "Plein écran" : "Fenêtre")
          LabeledContent(
            "Réserve", value: patch.reserve == 6 ? "Adaptative" : "\(patch.reserve) im.")
        } else {
          LabeledContent("Caméra", value: c.snapshot.cameras[patch.camera] ?? patch.camera)
          LabeledContent("Capture", value: "\(patch.captureWidth) × \(patch.height)")
          if patch.transform != nil {
            LabeledContent("Émission", value: patch.effect == "hd" ? "Vulkan · 1920 × 1080" : "Vulkan · miroir")
          }
          LabeledContent("Cadence cible", value: rate(patch.fps) + " i/s")
          if patch.proto == "OMT" {
            LabeledContent("Qualité", value: patch.quality ?? "SQ")
            if patch.supportsPacing {
              LabeledContent("Envoi TCP", value: patch.tcpMode ?? "Automatique")
            }
          }
        }
      } else {
        Picker(
          "Protocole",
          selection: Binding(
            get: { patch.proto },
            set: { proto in
              guard patch.proto != proto else { return }
              patch.proto = proto
              patch.sync = false
              patch.address = ""
            })
        ) {
          Text("OMT").tag("OMT")
          Text("NDI").tag("NDI").disabled(!c.snapshot.ndiReady)
        }.pickerStyle(.segmented)
        if !c.snapshot.ndiReady {
          Text("NDI indisponible sur cette station.").font(.caption).foregroundStyle(.secondary)
        }
        if i < 2 {
          ReceiveSettings(s: c.snapshot, p: $patch)
        } else {
          SendSettings(s: c.snapshot, p: $patch)
        }
      }
      if i == 2, let caps = c.snapshot.capture?[patch.camera], !caps.controls.isEmpty {
        Controls(c: c, p: $patch, caps: caps, live: live).id(patch.camera + String(live))
      }
      if live {
        LaneMeasurements(c: c, i: i)
      }
    }.instrument()
      .confirmationDialog(
        "Arrêter cette voie sur " + c.entry.name + " ?", isPresented: $stop,
        titleVisibility: .visible
      ) {
        Button("Arrêter cette voie", role: .destructive) {
          if live { c.command(["op": "stop", "lane": i + 1]) }
        }
      }
      .onDisappear { c.persist() }
  }
}
private struct LaneStatus: View {
  let c: Client
  let i: Int
  var body: some View {
    Text(c.telemetry.lanes[i].state)
      .font(.subheadline.monospacedDigit()).foregroundStyle(.secondary)
      .lineLimit(2, reservesSpace: true)
      .frame(maxWidth: .infinity, alignment: .leading)
  }
}

private struct LaneMeasurements: View {
  let c: Client
  let i: Int
  var body: some View {
    if i < 2, let ms = c.telemetry.lanes[i].queueMs {
      Text("Attente médiane · " + rate(ms) + " ms").font(.subheadline)
    }
    if i == 2, let v = c.telemetry.videoStats {
      Text(rate(v.fps) + " i/s · " + (v.mbps.map { rate($0) + " Mbit/s" } ?? "NDI"))
        .monospacedDigit()
      if let tcp = v.tcp {
        Text("TCP · " + rate(Double(tcp.rttUs) / 1000) + " ms aller-retour").font(.subheadline)
        Text("\(tcp.bytesRetrans) octets retransmis · \(tcp.timeoutEpisodes) expirations").font(
          .caption)
      }
    }
  }
}

private struct CameraResult: View {
  let c: Client
  var body: some View {
    if let result = c.telemetry.captureResult { Text(result).font(.caption) }
  }
}

private func option<V: Hashable, Content: View>(
  _ title: String, selection: Binding<V>, @ViewBuilder content: () -> Content
) -> some View {
  LabeledContent(title) {
    Picker(title, selection: selection, content: content).labelsHidden().accessibilityLabel(title)
  }
}

struct ReceiveSettings: View {
  let s: Snapshot
  @Binding var p: Patch
  var body: some View {
    VStack(alignment: .leading, spacing: 14) {
      if s.screens.isEmpty {
        Label(
          "Aucun écran détecté sur la station.",
          systemImage: "display.trianglebadge.exclamationmark"
        ).foregroundStyle(.orange).font(.callout)
      } else {
        option("Écran", selection: $p.display) {
          if !s.screens.contains(p.display) { Text("Choisir un écran").tag(p.display) }
          ForEach(s.screens, id: \.self) { Text($0).tag($0) }
        }
      }
      if s.vulkanAvailable == true || p.useVulkan {
        option("Rendu", selection: $p.useVulkan) {
          Text("Auto").tag(false)
          Text("Vulkan").tag(true).disabled(s.vulkanAvailable != true)
        }
        if p.useVulkan {
          Text(s.vulkanAvailable == true ? "Plein écran 1080p · flux principal" : "Vulkan indisponible · choisir Auto")
            .font(.caption).foregroundStyle(.secondary)
        }
      }
      Toggle("Plein écran", isOn: $p.full).disabled(p.useVulkan)
      Divider()
      Menu {
        if p.proto == "NDI" {
          ForEach(s.ndi, id: \.self) { name in Button(name) { p.address = name } }
          if s.ndi.isEmpty { Text("Aucune source NDI") }
        } else {
          ForEach(s.sources.keys.sorted(), id: \.self) { key in
            Button((s.sources[key] ?? key) + " · " + key) { p.address = key }
          }
          if s.sources.isEmpty { Text("Aucune source OMT") }
        }
      } label: {
        Label("Sources détectées", systemImage: "dot.radiowaves.left.and.right")
      }
      TextField(
        p.proto == "NDI" ? "Nom complet de la source NDI" : "Hôte et port, ex. 192.0.2.1:6501",
        text: $p.address
      )
      .textFieldStyle(.roundedBorder).input()
      option("Latence", selection: $p.reserve) {
        Text("Ultra Low · 0 image").tag(0)
        Text("Live · 1 image").tag(1)
        Text("Synchronisé · 2 images").tag(2)
        Text("Sécurisé · 4 images").tag(4)
        if s.adaptivePlayout == true { Text("Adaptatif · 1 à 6 images").tag(6) }
      }
      if p.proto == "OMT" {
        Toggle("Horloge OMT", isOn: $p.sync).disabled(p.reserve == 0 || p.reserve == 6)
      } else {
        Toggle("Aperçu NDI", isOn: Binding(get: { p.preview == true }, set: { p.preview = $0 })).disabled(p.useVulkan)
      }
    }.pickerStyle(.menu)
  }
}
struct SendSettings: View {
  let s: Snapshot
  @Binding var p: Patch
  var modes: [CaptureMode] { s.capture?[p.camera]?.profiles ?? CaptureMode.legacy }
  var current: CaptureMode? {
    modes.first {
      $0.width == p.captureWidth && $0.height == p.height
        && ($0.format == p.format || p.format == nil)
    }
  }
  var body: some View {
    VStack(alignment: .leading, spacing: 12) {
      option(
        "Caméra", selection: Binding(get: { p.camera }, set: { p.selectCamera($0, s.capture?[$0]) })
      ) {
        if !s.cameras.keys.contains(p.camera) { Text("Choisir une source").tag(p.camera) }
        ForEach(s.cameras.keys.sorted(), id: \.self) { key in Text(s.cameras[key] ?? key).tag(key) }
      }
      if s.cameras.isEmpty {
        Text("Aucune caméra détectée. Actualiser les sources après branchement.").font(.caption)
      }
      if s.cameras[p.camera] != nil {
        option(
          "Format",
          selection: Binding(
            get: { current?.id ?? "" },
            set: { id in
              if let m = modes.first(where: { $0.id == id }) { p.select(m) }
            })
        ) {
          if current == nil { Text("Choisir").tag("") }
          ForEach(modes) { Text($0.id).tag($0.id) }
        }
        option("Cadence", selection: $p.fps) {
          if current?.rates.contains(p.fps) != true { Text("Choisir").tag(p.fps) }
          ForEach(current?.rates ?? [], id: \.self) { Text($0.formatted() + " i/s").tag($0) }
        }
        if p.samples.count > 1 {
          option("YUV", selection: Binding(get: { p.sample }, set: { p.sampling = $0; if !p.canProcess {p.transform=nil} })) {
            Text("4:2:0").tag("420")
            Text("4:2:2").tag("422")
          }
        }
        if s.cameraVulkan == true || p.transform != nil {
          option("Traitement caméra", selection: $p.effect) {
            Text("Direct").tag("direct")
            Text("Vulkan · miroir horizontal").tag("mirror").disabled(!p.canProcess || s.cameraVulkan != true)
            Text("Vulkan · UHD vers 1080p").tag("hd").disabled(!p.canProcess || p.height != 2160 || s.cameraVulkan != true)
          }
          if !p.supportsCamera(s) {
            Text("Profil incompatible · choisir Direct").foregroundStyle(.orange)
          }
        }
        if p.proto == "OMT" {
          option("Interface", selection: $p.ip) {
            if !s.interfaces.contains(p.ip) { Text("Choisir").tag(p.ip) }
            ForEach(s.interfaces, id: \.self) { Text($0).tag($0) }
          }
          option("Qualité", selection: Binding(get: { p.quality ?? "SQ" }, set: { p.quality = $0 }))
          {
            ForEach(["LQ", "SQ", "HQ"], id: \.self) { Text($0).tag($0) }
          }
          option(
            "Fils d’encodage", selection: Binding(get: { p.threads ?? 0 }, set: { p.threads = $0 })
          ) {
            Text("Auto").tag(0)
            ForEach(1...4, id: \.self) { Text(String($0)).tag($0) }
          }
          if !p.supportsTCP(s) {
            Button("TCP adaptatif indisponible · revenir en automatique") { p.tcpMode = nil }
          } else if s.tcpPacing == true && p.supportsPacing {
            option("Envoi TCP", selection: $p.tcpMode) {
              Text("Automatique").tag(String?.none)
              Text("Direct").tag(Optional("direct"))
              if s.tcpAdaptive == true {
                Text("Adaptatif · selon le réseau").tag(Optional("adaptive"))
              }
              Text("32 Kio").tag(Optional("spread"))
              Text("16 Kio").tag(Optional("balanced"))
              Text("8 Kio").tag(Optional("paced"))
            }
          }
        }
      }
    }.pickerStyle(.menu)
  }
}
struct Controls: View {
  let c: Client
  @Binding var p: Patch
  let caps: CameraCaps
  let live: Bool
  @State private var edits: [String: Double] = [:]
  func value(_ control: CaptureControl) -> Binding<Double> {
    Binding(
      get: { edits[control.key] ?? p.settings?[control.key] ?? control.value },
      set: { n in
        var values = live ? edits : p.settings ?? [:]
        values[control.key] = n
        if let mode = control.mode, let m = control.manual { values[mode] = m }
        for child in caps.controls where child.mode == control.key && child.manual != n {
          values[child.key] = nil
        }
        if live { edits = values } else { p.settings = values }
      })
  }
  var body: some View {
    DisclosureGroup("Réglages caméra") {
      VStack(alignment: .leading, spacing: 12) {
        Text("Modifier un réglage automatique le passe en manuel.").font(.caption).foregroundStyle(
          .secondary)
        ForEach(caps.controls) { item in
          let b = value(item)
          let limit =
            item.key == "ExposureTime" ? min(item.max, floor(1_000_000 / max(1, p.fps))) : item.max
          if let options = item.choices {
            option(item.label, selection: b) {
              ForEach(options.keys.sorted(), id: \.self) { k in
                if let x = Double(k) { Text(options[k] ?? k).tag(x) }
              }
            }
          } else if limit > item.min && item.step > 0 {
            LabeledContent(item.label, value: b.wrappedValue.formatted())
            Slider(value: b, in: item.min...limit, step: item.step).accessibilityLabel(item.label)
          }
        }
        if live {
          Button("Appliquer à la caméra") {
            c.command(["op": "adjust", "camera": p.camera, "settings": edits])
            edits = [:]
          }.disabled(edits.isEmpty || c.pending)
          CameraResult(c: c)
        } else {
          Button("Retirer les consignes") { p.settings = nil }
        }
      }.padding(.top, 12)
    }
  }
}
