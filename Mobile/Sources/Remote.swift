import NIOCore
import SwiftUI

struct Profile: Codable {
  var entry: Entry
  var pin = ""
  var remember = false
}
enum StateOfLink: String {
  case offline = "Hors ligne"
  case connecting = "Connexion…"
  case online = "En ligne"
  case verify = "Vérifier la clé"
  case login = "Identification"
  case mismatch = "Identité différente"
  case reconnect = "Reconnexion…"
}

@MainActor @Observable final class Client: Identifiable {
  let id: UUID
  var profile: Profile
  var snapshot = Snapshot()
  var state = StateOfLink.offline
  var message = ""
  var candidate = ""
  var pending = false
  var patches = [Patch(), Patch(), Patch()]
  var demo = false
  @ObservationIgnored var save: () -> Void = {}
  @ObservationIgnored private var link: SSHLink?
  @ObservationIgnored private var control: Channel?
  @ObservationIgnored private var deadline = Date.distantFuture
  @ObservationIgnored private var retry = Date.distantFuture
  @ObservationIgnored private var interval = 3.0
  @ObservationIgnored private var temporary: String?
  @ObservationIgnored private var shouldStore = false
  var online: Bool { state == .online }
  var entry: Entry { profile.entry }
  init(_ p: Profile) {
    id = p.entry.id
    profile = p
    if p.entry.patches.count == 3 { patches = p.entry.patches }
  }
  func connect(password: String? = nil, remember: Bool = false) {
    guard !demo, entry.valid else { return }
    close()
    var secret = password
    if !profile.pin.isEmpty && secret == nil {
      if profile.remember { secret = Vault.read(id) }
      guard secret != nil else {
        state = .login
        return
      }
    }
    shouldStore = password != nil && remember
    temporary = shouldStore ? password : nil
    if password != nil && !remember && profile.remember {
      guard Vault.save(nil, for: id) else {
        message = "Trousseau indisponible"
        return
      }
      profile.remember = false
      save()
    }
    message = ""
    state = .connecting
    deadline = Date().addingTimeInterval(15)
    let session = SSHLink()
    link = session
    session.start(entry, pin: profile.pin, password: secret) { [weak self, weak session] event in
      DispatchQueue.main.async { [weak self, weak session] in
        guard let self, let session, self.link === session else { return }
        self.handle(event)
      }
    }
  }
  func close() {
    let session = link
    link = nil
    control = nil
    session?.close()
    temporary = nil
    pending = false
    state = .offline
    retry = .distantFuture
    deadline = .distantFuture
  }
  func resume() {
    guard state == .offline, profile.remember, entry.auto else { return }
    connect()
  }
  private func interrupted() {
    close()
    message =
      "Station inaccessible. Vérifier le Wi-Fi, l’autorisation Réseau local et le port SSH 22."
    if profile.remember && entry.auto {
      state = .reconnect
      retry = Date().addingTimeInterval(interval)
      interval = min(interval * 2, 60)
    }
  }
  private func handle(_ event: LinkEvent) {
    switch event {
    case .lost: interrupted()
    case .key(let value):
      close()
      candidate = value
      state = .verify
    case .changed:
      close()
      profile.entry.auto = false
      save()
      state = .mismatch
      message = "La clé SSH a changé. Vérifier la station avant de la réassocier."
    case .denied:
      close()
      profile.entry.auto = false
      save()
      state = .login
      message = "Accès refusé. Vérifier le compte et l’authentification SSH par mot de passe."
    case .opened(let channel):
      control = channel
      transmit(["op": "status"])
    case .reply(let data):
      guard let s = try? JSONDecoder().decode(Snapshot.self, from: data),
        s.lanes.count == 3, let uid = s.uid, !uid.isEmpty
      else {
        close()
        message = "Réponse de station incompatible."
        return
      }
      guard entry.uid.isEmpty || entry.uid == uid else {
        close()
        profile.entry.auto = false
        save()
        state = .mismatch
        message = "Ce client a un autre identifiant."
        return
      }
      let first = !online
      pending = false
      deadline = .distantFuture
      interval = 3
      if first {
        profile.entry.uid = uid
        profile.entry.auto = true
        if let temporary, shouldStore {
          profile.remember = Vault.save(temporary, for: id)
          if !profile.remember { message = "Connecté, mais le trousseau est indisponible." }
        }
        temporary = nil
      }
      let previous = patches
      for i in 0..<3 {
        if s.lanes[i].active, let route = s.lanes[i].route {
          patches[i].apply(route)
        } else if i < 2 && patches[i].display.isEmpty && s.screens.indices.contains(i) {
          patches[i].display = s.screens[i]
        } else if i == 2 && patches[i].ip.isEmpty && s.interfaces.count == 1 {
          patches[i].ip = s.interfaces[0]
        }
      }
      state = .online
      snapshot = s
      if !s.error.isEmpty { message = s.error }
      if first || previous != patches { persist() }
    }
  }
  func acceptKey() {
    guard state == .verify, !candidate.isEmpty else { return }
    profile.pin = candidate
    candidate = ""
    state = .login
    save()
  }
  func persist() {
    if !demo {
      profile.entry.patches = patches
      save()
    }
  }
  func tick() {
    if demo { return }
    if Date() > deadline {
      interrupted()
      return
    }
    if Date() >= retry {
      connect()
      return
    }
    if online && !pending { transmit(["op": "status"]) }
  }
  private func transmit(_ request: [String: Any]) {
    guard let control, !pending, let data = try? JSONSerialization.data(withJSONObject: request),
      data.count < 65536
    else { return }
    pending = true
    deadline = Date().addingTimeInterval(12)
    SSHLink.send(data, to: control)
  }
  func command(_ request: [String: Any]) {
    guard online, !pending, let op = request["op"] as? String,
      ["receive", "send", "stop", "refresh", "adjust", "remember", "clear"].contains(op)
    else { return }
    message = ""
    if demo {
      if let lane = request["lane"] as? Int, (1...3).contains(lane) {
        let active = op != "stop"
        snapshot.lanes[lane - 1].active = active
        snapshot.lanes[lane - 1].state = active ? "Simulation · 30 i/s" : "Arrêté"
      }
      if op == "remember" {
        snapshot.startup = (0..<2).filter { snapshot.lanes[$0].active }.map { _ in WireRoute() }
      }
      if op == "clear" { snapshot.startup = [] }
      return
    }
    transmit(request)
  }
  func allowed(_ i: Int) -> Bool {
    guard online, !pending, !snapshot.lanes[i].active else { return false }
    let p = patches[i]
    let s = snapshot
    guard p.proto == "OMT" || s.ndiReady else { return false }
    if i < 2 {
      return s.screens.contains(p.display)
        && !p.address.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        && (p.reserve != 6 || s.adaptivePlayout == true)
    }
    return s.cameras[p.camera] != nil && (p.proto == "NDI" || s.interfaces.contains(p.ip))
      && (s.capture?[p.camera]?.validate(p) ?? (p.format == nil)) && p.samples.contains(p.sample)
  }
  func start(_ i: Int) {
    guard allowed(i) else { return }
    patches[i].address = patches[i].address.trimmingCharacters(in: .whitespacesAndNewlines)
    persist()
    command(patches[i].command(i))
  }
  static func sample(_ windows: Bool) -> Client {
    let name = windows ? "Studio B" : "Plateau A"
    let s = Client(
      Profile(entry: Entry(name: name, host: "demo.local", user: "demo", windows: windows)))
    s.demo = true
    s.state = .online
    s.snapshot.screens = windows ? ["Display 1"] : ["HDMI-A-1", "HDMI-A-2"]
    s.snapshot.ndiReady = true
    s.snapshot.adaptivePlayout = true
    s.snapshot.tcpPacing = windows
    s.snapshot.cpu = windows ? 24 : 38
    s.snapshot.rx = windows ? 0 : 84
    s.snapshot.tx = windows ? 154 : 0
    s.snapshot.version = "0.5.0"
    s.snapshot.sources = ["192.0.2.1:6501": "Scène · Jardin", "192.0.2.1:6502": "Scène · Cour"]
    s.snapshot.ndi = ["Studio (Caméra)", "Scène (Fond)"]
    s.snapshot.interfaces = ["192.0.2.2"]
    s.snapshot.cameras = ["demo": windows ? "Caméra USB" : "Caméra CSI"]
    s.snapshot.capture = [
      "demo": CameraCaps(
        modes: [
          CaptureMode(width: 1920, height: 1080, format: "mjpeg", rates: [25, 30]),
          CaptureMode(width: 3840, height: 2160, format: "mjpeg", rates: [15]),
        ],
        controls: [
          CaptureControl(key: "gain", label: "Gain", min: 0, max: 100, step: 1, value: 40)
        ], note: "")
    ]
    for i in 0..<2 {
      s.patches[i].display = s.snapshot.screens.indices.contains(i) ? s.snapshot.screens[i] : ""
      s.patches[i].address = "192.0.2.1:" + String(6501 + i)
      s.patches[i].reserve = 1
    }
    s.patches[2].selectCamera("demo", s.snapshot.capture?["demo"])
    s.patches[2].ip = "192.0.2.2"
    s.start(windows ? 2 : 0)
    return s
  }
}

@MainActor @Observable final class Desk {
  var clients = [Client]()
  var found = [String: Found]()
  var problem = ""
  var selected: UUID?
  var demo = false
  private var samples = [Client]()
  private let browser = Bonjour()
  private let key = "stationProfiles.v1"
  var visible: [Client] { demo ? samples : clients }
  var nearby: [Found] {
    var seen = Set(clients.map { $0.entry.uid })
    return found.values.sorted { $0.name < $1.name }.filter { seen.insert($0.id).inserted }
  }
  init() {
    if let data = UserDefaults.standard.data(forKey: key),
      let entries = try? JSONDecoder().decode([Profile].self, from: data)
    {
      for p in entries { append(p) }
    }
    browser.change = { [weak self] name, item in
      guard let self else { return }
      self.found[name] = item
      guard let f = item, let c = self.clients.first(where: { $0.entry.uid == f.id }),
        c.entry.host != f.host
      else { return }
      if !c.online && !c.profile.pin.isEmpty {
        c.profile.entry.host = f.host
        if !self.demo { c.resume() }
      }
    }
    browser.failure = { [weak self] error in self?.problem = error }
    #if DEBUG && targetEnvironment(simulator)
      if ProcessInfo.processInfo.arguments.contains("-demo") {
        setDemo(true)
        selected = samples[ProcessInfo.processInfo.arguments.contains("-send") ? 1 : 0].id
        return
      }
    #endif
    browser.start()
  }
  private func append(_ p: Profile) {
    let c = Client(p)
    c.save = { [weak self] in self?.save() }
    clients.append(c)
  }
  func add(_ entry: Entry) {
    guard entry.valid else { return }
    if let existing = clients.first(where: {
      entry.uid.isEmpty ? $0.entry.host == entry.host : $0.entry.uid == entry.uid
    }) {
      selected = existing.id
      return
    }
    append(Profile(entry: entry))
    save()
    selected = entry.id
    clients.last?.connect()
  }
  func forget(_ c: Client) {
    guard !c.demo else { return }
    c.close()
    if !Vault.save(nil, for: c.id) {
      c.message = "Déverrouiller le trousseau avant de retirer la station."
      return
    }
    clients.removeAll { $0.id == c.id }
    selected = nil
    save()
  }
  func save() {
    if let data = try? JSONEncoder().encode(clients.map(\.profile)) {
      UserDefaults.standard.set(data, forKey: key)
    }
  }
  func setDemo(_ value: Bool) {
    selected = nil
    demo = value
    if value {
      suspend()
      samples = [Client.sample(false), Client.sample(true)]
    } else {
      samples = []
      clients.forEach { $0.resume() }
    }
  }
  func suspend() {
    for c in clients {
      c.persist()
      c.close()
    }
  }
}
