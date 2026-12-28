import CryptoKit
import Foundation
import NIOCore
import NIOPosix
import NIOSSH
import Security

enum Vault {
  private static func query(_ id: UUID) -> [String: Any] {
    [
      kSecClass as String: kSecClassGenericPassword,
      kSecAttrService as String: "fr.philatub.arborescence.remote.ssh",
      kSecAttrAccount as String: id.uuidString,
    ]
  }
  static func read(_ id: UUID) -> String? {
    var q = query(id)
    q[kSecReturnData as String] = true
    var item: CFTypeRef?
    guard SecItemCopyMatching(q as CFDictionary, &item) == errSecSuccess, let d = item as? Data
    else { return nil }
    return String(data: d, encoding: .utf8)
  }
  static func save(_ secret: String?, for id: UUID) -> Bool {
    let q = query(id)
    guard let secret else {
      let code = SecItemDelete(q as CFDictionary)
      return code == errSecSuccess || code == errSecItemNotFound
    }
    let v =
      [
        kSecValueData as String: Data(secret.utf8),
        kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
      ] as [String: Any]
    let code = SecItemUpdate(q as CFDictionary, v as CFDictionary)
    if code == errSecItemNotFound {
      return SecItemAdd(q.merging(v) { _, new in new } as CFDictionary, nil) == errSecSuccess
    }
    return code == errSecSuccess
  }
}

enum LinkEvent {
  case key(String)
  case changed, denied
  case opened(Channel)
  case reply(Data)
  case lost
}

private enum LinkFailure: Error { case untrusted, credentials, malformed }
private typealias Deliver = @Sendable (LinkEvent) -> Void

// Only the server key is requested on first contact. The password may be
// offered once, on a fresh handshake that matches the approved fingerprint.
private final class Login: NIOSSHClientUserAuthenticationDelegate,
  NIOSSHClientServerAuthenticationDelegate
{
  let user: String, pin: String
  var password: String?
  var verified = false
  let report: Deliver
  init(_ user: String, _ pin: String, _ password: String?, _ report: @escaping Deliver) {
    self.user = user
    self.pin = pin
    self.password = password
    self.report = report
  }
  func validateHostKey(
    hostKey: NIOSSHPublicKey, validationCompletePromise p: EventLoopPromise<Void>
  ) {
    let parts = String(openSSHPublicKey: hostKey).split(separator: " ")
    guard parts.count > 1, let bytes = Data(base64Encoded: String(parts[1])) else {
      p.fail(LinkFailure.malformed)
      return
    }
    let signature =
      "SHA256:"
      + Data(SHA256.hash(data: bytes)).base64EncodedString().replacingOccurrences(of: "=", with: "")
    guard !pin.isEmpty, signature == pin else {
      report(pin.isEmpty ? .key(signature) : .changed)
      p.fail(LinkFailure.untrusted)
      return
    }
    verified = true
    p.succeed(())
  }
  func nextAuthenticationType(
    availableMethods methods: NIOSSHAvailableUserAuthenticationMethods,
    nextChallengePromise p: EventLoopPromise<NIOSSHUserAuthenticationOffer?>
  ) {
    guard verified, methods.contains(.password), let secret = password, !secret.isEmpty else {
      report(.denied)
      p.fail(LinkFailure.credentials)
      return
    }
    password = nil
    p.succeed(.init(username: user, serviceName: "", offer: .password(.init(password: secret))))
  }
}
private final class Relay: ChannelInboundHandler {
  typealias InboundIn = SSHChannelData
  private var line = Data()
  let command: String
  let report: Deliver
  init(_ command: String, _ report: @escaping Deliver) {
    self.command = command
    self.report = report
  }
  func channelActive(context: ChannelHandlerContext) {
    let channel = context.channel
    let request = SSHChannelRequestEvent.ExecRequest(command: command, wantReply: false)
    context.triggerUserOutboundEvent(request).whenFailure { _ in channel.close(promise: nil) }
    report(.opened(channel))
  }
  func channelRead(context: ChannelHandlerContext, data: NIOAny) {
    let packet = unwrapInboundIn(data)
    guard packet.type == .channel, case .byteBuffer(let bytes) = packet.data else { return }
    line.append(contentsOf: bytes.readableBytesView)
    guard line.count <= 2_000_000 else {
      context.close(promise: nil)
      return
    }
    while let i = line.firstIndex(of: 10) {
      let frame = Data(line[..<i])
      line.removeSubrange(...i)
      if !frame.isEmpty { report(.reply(frame)) }
    }
  }
  func errorCaught(context: ChannelHandlerContext, error: Error) { context.close(promise: nil) }
}
private final class CloseOnError: ChannelInboundHandler {
  typealias InboundIn = Any
  func errorCaught(context: ChannelHandlerContext, error: Error) { context.close(promise: nil) }
}

final class SSHLink: @unchecked Sendable {
  private static let group = MultiThreadedEventLoopGroup(numberOfThreads: 2)
  private let lock = NSLock()
  private var root: Channel?
  private var closed = false
  private func register(_ ch: Channel) -> Bool {
    lock.lock()
    defer { lock.unlock() }
    guard !closed else { return false }
    root = ch
    return true
  }
  func close() {
    lock.lock()
    closed = true
    let old = root
    root = nil
    lock.unlock()
    old?.close(promise: nil)
  }
  deinit { close() }
  func start(
    _ entry: Entry, pin: String, password: String?, report: @escaping @Sendable (LinkEvent) -> Void
  ) {
    let login = Login(entry.user, pin, password, report)
    let command = entry.stationCommand
    let bootstrap = ClientBootstrap(group: Self.group).connectTimeout(.seconds(7))
      .channelInitializer { channel in
        channel.eventLoop.makeCompletedFuture {
          let ssh = NIOSSHHandler(
            role: .client(.init(userAuthDelegate: login, serverAuthDelegate: login)),
            allocator: channel.allocator, inboundChildChannelInitializer: nil)
          try channel.pipeline.syncOperations.addHandler(ssh)
          try channel.pipeline.syncOperations.addHandler(CloseOnError())
        }
      }
    bootstrap.connect(host: entry.host, port: 22).flatMap {
      [weak self] channel -> EventLoopFuture<Channel> in
      guard self?.register(channel) == true else {
        channel.close(promise: nil)
        return channel.eventLoop.makeFailedFuture(LinkFailure.credentials)
      }
      channel.closeFuture.whenComplete { _ in report(.lost) }
      do {
        let ssh = try channel.pipeline.syncOperations.handler(type: NIOSSHHandler.self)
        let promise = channel.eventLoop.makePromise(of: Channel.self)
        ssh.createChannel(promise) { child, kind in
          guard kind == .session else {
            return child.eventLoop.makeFailedFuture(LinkFailure.malformed)
          }
          return child.eventLoop.makeCompletedFuture {
            try child.pipeline.syncOperations.addHandler(Relay(command, report))
          }
        }
        return promise.futureResult
      } catch { return channel.eventLoop.makeFailedFuture(error) }
    }.whenComplete { result in
      switch result {
      case .success(let ch): ch.closeFuture.whenComplete { _ in report(.lost) }
      case .failure: report(.lost)
      }
    }
  }
  static func send(_ bytes: Data, to channel: Channel) {
    var buffer = channel.allocator.buffer(capacity: bytes.count + 1)
    buffer.writeBytes(bytes)
    buffer.writeInteger(UInt8(10))
    let packet = SSHChannelData(type: .channel, data: .byteBuffer(buffer))
    channel.writeAndFlush(packet).whenFailure { _ in channel.close(promise: nil) }
  }
}
