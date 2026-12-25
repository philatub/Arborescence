import Foundation
@main struct TestFleet {
    static func main() throws {
        var retries=SSHRetry()
        for seconds in [4,8,16,32,60,60] {
            precondition(retries.next("Connection refused")==seconds)
        }
        retries.reset()
        precondition(retries.next("Connection timed out")==4)
        for error in ["Permission denied (publickey,password).","Host key verification failed.","REMOTE HOST IDENTIFICATION HAS CHANGED!"] {
            precondition(retries.next(error)==nil)
            precondition(retries.next("")==nil)
            retries.reset()
        }
        let station=Station(Entry(name:"Test",host:"192.0.2.1",user:"test"))
        precondition(station.canReconnect)
        station.entry.auto=false
        precondition(!station.canReconnect)
        station.entry.auto=true
        station.disconnect()
        precondition(!station.canReconnect)
        var old=Patch()
        old.sync=true
        let legacy=try JSONDecoder().decode(Patch.self,from:JSONEncoder().encode(old))
        precondition(legacy.reserve==4)
        for proto in ["OMT","NDI"] {
            for n in [0,1,2,4] {
                var route=legacy
                route.proto=proto;route.reserve=n
                let command=route.command(0)
                precondition(command["latency"] as? Int == n)
                precondition(command["sync"] as? Bool == (proto=="OMT" && n>0))
                let wire=try JSONDecoder().decode(WireRoute.self,from:JSONSerialization.data(withJSONObject:command))
                var restored=Patch()
                restored.apply(wire)
                precondition(restored.reserve==n)
            }
        }
        let dir=FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let f=Fleet(folder:dir)
        defer {try? FileManager.default.removeItem(at:dir)}
        for i in 1...4 {
            let e=Entry(name:"Pi \(i)",host:"192.0.2.\(i)",user:"test")
            precondition(e.valid)
            precondition(e.stationCommand.contains("pi/remote.sh"))
            let s=f.register(e)
            s.connected=true
            s.snapshot.screens=["HDMI-A-1","HDMI-A-2"]
            for n in 0..<2 {
                s.entry.patches[n].address="192.0.2.10:\(6500+(i-1)*2+n+1)"
                s.entry.patches[n].display=s.snapshot.screens[n]
                precondition(s.canStart(n))
            }
        }
        f.stations[3].entry.windows=true
        f.remember("Salle")
        precondition(f.online.count==4)
        let first=f.stations[0],last=f.stations[3]
        first.snapshot.lanes[0].active=true
        first.entry.patches[0].address="live"
        last.entry.patches[1].address="changed"
        f.recall(f.scenes[0])
        precondition(first.entry.patches[0].address=="live")
        precondition(last.entry.patches[1].address=="192.0.2.10:6508")
        let restored=Fleet(folder:dir)
        precondition(restored.stations.count==4 && restored.scenes.count==1)
        precondition(restored.stations[2].entry.patches[0].address=="192.0.2.10:6505")
        precondition(restored.stations[3].entry.stationCommand == #"cmd.exe /d /c Arborescence\station.cmd"#)
        precondition(restored.stations[0].entry.windows == nil)
        let item=Found(id:"fake",name:"Nouveau",host:"192.0.2.5")
        f.found=["a":item,"b":item]
        precondition(f.nearby.count==1)
        precondition(!Entry(name:"test",host:"-invalid",user:"test").valid)
        print("OK · 4 stations simulées, 8 sorties, sauvegarde, rappel, protection des voies actives et dédoublonnage")
    }
}
