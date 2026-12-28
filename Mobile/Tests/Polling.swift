import Foundation
import Observation

@main @MainActor struct Polling {
  static func main() async throws {
    let c = Client(Profile(entry: Entry(name: "Test", host: "test.local", user: "test")))
    let channel = Channel()
    func emit(_ event: LinkEvent) async {
      SSHLink.deliver!(event)
      await withCheckedContinuation { done in DispatchQueue.main.async { done.resume() } }
    }
    func reply(_ active: Bool, _ n: Int = 0, error: String = "") async {
      let off: [String: Any] = ["active": false, "state": "off"]
      let lane: [String: Any] = [
        "active": active, "state": "test \(n)", "frames": n,
        "route": [
          "protocol": "OMT", "camera": "usb", "ip": "192.0.2.1", "height": 1080, "fps": 30,
        ],
      ]
      let state: [String: Any] = [
        "lanes": [off, off, lane], "health": "", "uid": "test", "error": error,
        "screens": ["A", "B"], "interfaces": ["192.0.2.1"], "cameras": ["usb": "USB"],
        "sources": [:],
        "ndi": [], "ndiReady": true, "cpu": n, "rx": n, "tx": n,
      ]
      await emit(.reply(try! JSONSerialization.data(withJSONObject: state)))
    }
    c.connect()
    await emit(.opened(channel))
    await reply(false)
    c.patches[2].camera = "usb"
    precondition(c.allowed(2))
    var disabledStart = 0
    var disabledStop = 0
    for n in 1...20 {
      c.tick()
      if !c.allowed(2) { disabledStart += 1 }
      await reply(false, n)
    }
    precondition(c.telemetry.cpu == 20)
    c.tick()
    c.start(2)
    c.start(2)
    precondition(c.pending && channel.sent.last == "status")
    await reply(false)
    precondition(c.pending && channel.sent.last == "send")
    await reply(true)
    precondition(!c.pending && c.snapshot.lanes[2].active)
    precondition(channel.sent.filter { $0 == "send" }.count == 1)
    final class Flag: @unchecked Sendable { var changed = false }
    let flag = Flag()
    withObservationTracking {
      _ = c.allowed(2)
      _ = c.patches[2]
      _ = c.snapshot.lanes[2].active
      _ = c.pending
    } onChange: {
      flag.changed = true
    }
    for n in 1...20 {
      c.tick()
      if c.pending { disabledStop += 1 }
      await reply(true, n)
    }
    precondition(disabledStart == 0 && disabledStop == 0)
    print(
      "Indisponibilités sur 20 sondages par état · Émettre", disabledStart, "Arrêter", disabledStop)
    precondition(!flag.changed)
    c.tick()
    c.command(["op": "stop", "lane": 3])
    precondition(c.pending && channel.sent.last == "status")
    await reply(true)
    precondition(c.pending && channel.sent.last == "stop")
    await reply(true)
    precondition(c.pending)
    try await Task.sleep(for: .milliseconds(400))
    precondition(channel.sent.last == "status")
    await reply(false)
    precondition(!c.pending && c.allowed(2))
    precondition(channel.sent.filter { $0 == "stop" }.count == 1)
    c.tick()
    c.start(2)
    await reply(true)
    precondition(!c.pending && channel.sent.last == "status")
    c.command(["op": "stop", "lane": 3])
    await reply(true, error: "Arrêt refusé")
    precondition(!c.pending && c.message == "Arrêt refusé")
    c.tick()
    c.command(["op": "stop", "lane": 3])
    c.close()
    await reply(true)
    precondition(!c.pending && !c.online && channel.sent.last == "status")
    print(
      "OK · télémétrie isolée, double appui, commande pendant sondage, arrêt différé, conflit, erreur et déconnexion"
    )
  }
}
