import Foundation

// The offline executable links this relay instead of Link.swift.
final class Channel {
  var sent: [String] = []
}
enum LinkEvent {
  case key(String)
  case changed, denied
  case opened(Channel)
  case reply(Data)
  case lost
}
enum Vault {
  static func read(_ id: UUID) -> String? { nil }
  static func save(_ value: String?, for id: UUID) -> Bool { false }
}
final class SSHLink {
  static var deliver: ((LinkEvent) -> Void)?
  func start(_ entry: Entry, pin: String, password: String?, report: @escaping (LinkEvent) -> Void)
  {
    SSHLink.deliver = report
  }
  func close() {}
  static func send(_ bytes: Data, to channel: Channel) {
    let packet = try! JSONSerialization.jsonObject(with: bytes) as! [String: Any]
    channel.sent.append(packet["op"] as! String)
  }
}
