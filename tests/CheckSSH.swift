import Foundation

// Local OpenSSH control sockets only. No login, station command or disconnect.
@main struct CheckSSH {
    static func main() throws {
        let data = try Data(contentsOf: appFolder.appendingPathComponent("stations.json"))
        let stations = try JSONDecoder().decode([Entry].self, from: data).filter { $0.auto && $0.valid }
        guard !stations.isEmpty else {
            print("Aucune station en connexion automatique.")
            exit(2)
        }
        var missing = 0
        for (i, entry) in stations.enumerated() {
            let args = ssh(entry, interactive: false).arguments ?? []
            guard let index = args.firstIndex(of: "-S"), args.indices.contains(index + 1),
                  args[index + 1] != "none" else {
                print("Station \(i+1) · sans socket de contrôle, vérifier la vue générale")
                missing += 1
                continue
            }
            let check = Process()
            check.executableURL = URL(fileURLWithPath: "/usr/bin/ssh")
            check.arguments = ["-F","/dev/null","-S",args[index + 1],"-O","check",entry.target]
            check.standardInput = FileHandle.nullDevice
            let result = Pipe()
            check.standardError = result
            try check.run()
            check.waitUntilExit()
            let message = String(decoding: result.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
            let label = "Station \(i+1) · " + (entry.windows == true ? "Windows" : "Pi")
            if check.terminationStatus == 0 {
                let pid = message.range(of: #"pid=[0-9]+"#, options: .regularExpression)
                print(label, "· session SSH présente", pid.map { String(message[$0]) } ?? "")
            } else {
                missing += 1
                print(label, "· aucune session partagée")
            }
        }
        if missing > 0 { exit(1) }
    }
}
