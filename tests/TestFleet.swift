import Foundation
@main struct TestFleet {
    static func main() throws {
        let tcp=try JSONDecoder().decode(TCPStats.self,from:Data(#"{"bytesOut":5000000000,"bytesRetrans":5000000,"timeoutEpisodes":1,"fastRetrans":2,"rttUs":100}"#.utf8))
        precondition(tcp.retransmittedPercent==0.1)
        var gpu=Patch()
        gpu.full=false; gpu.proto="NDI"; gpu.preview=true
        precondition(gpu.command(0)["vulkan"] == nil)
        gpu.useVulkan=true
        precondition(gpu.full && gpu.preview != true && !gpu.supportsRenderer(Snapshot()))
        precondition(gpu.command(2)["vulkan"] == nil)
        var verifiedGPU=Patch()
        let gpuPacket=try JSONSerialization.data(withJSONObject:gpu.command(1))
        verifiedGPU.apply(try JSONDecoder().decode(WireRoute.self,from:gpuPacket))
        precondition(verifiedGPU.useVulkan && verifiedGPU.supportsRenderer(Snapshot(vulkanAvailable:true)))
        verifiedGPU.useVulkan=false
        precondition(verifiedGPU.command(1)["vulkan"] == nil)
        var cameraGPU=Patch()
        cameraGPU.height=2160
        cameraGPU.effect="hd"
        precondition(cameraGPU.outputWidth==1920 && cameraGPU.outputHeight==1080)
        precondition(!cameraGPU.supportsCamera(Snapshot()) && !cameraGPU.supportsPacing)
        precondition(cameraGPU.supportsCamera(Snapshot(cameraVulkan:true)))
        precondition(cameraGPU.command(2)["height"] as? Int == 2160)
        precondition(cameraGPU.command(0)["transform"] == nil)
        for proto in ["NDI","OMT"] {
            cameraGPU.proto=proto
            let data=try JSONSerialization.data(withJSONObject:cameraGPU.command(2))
            var restored=Patch()
            restored.apply(try JSONDecoder().decode(WireRoute.self,from:data))
            precondition(restored.effect=="hd" && restored.outputHeight==1080)
        }
        cameraGPU.sampling="422"
        precondition(!cameraGPU.supportsCamera(Snapshot(cameraVulkan:true)))
        cameraGPU.effect="direct"
        precondition(cameraGPU.command(2)["transform"] == nil)
        var paced=Patch()
        paced.height=2160; paced.fps=15; paced.tcpMode="balanced"
        let payload=try JSONSerialization.data(withJSONObject:paced.command(2))
        var replay=Patch()
        replay.apply(try JSONDecoder().decode(WireRoute.self,from:payload))
        precondition(replay.tcpMode=="balanced")
        paced.tcpMode="adaptive"
        precondition(!paced.supportsTCP(Snapshot(tcpPacing:true)))
        precondition(paced.supportsTCP(Snapshot(tcpPacing:true,tcpAdaptive:true)))
        precondition(paced.command(2)["tcpMode"] as? String == "adaptive")
        paced.proto="NDI"
        precondition(paced.supportsTCP(Snapshot()))
        precondition(paced.command(2)["tcpMode"]==nil)
        paced.proto="OMT"; paced.fps=30
        precondition(paced.command(2)["tcpMode"]==nil)
        let caps=CameraCaps(modes:[
            CaptureMode(width:1920,height:1080,format:"mjpeg",rates:[29.97,30,60]),
            CaptureMode(width:1920,height:1080,format:"yuyv422",rates:[5])
        ],controls:[CaptureControl(key:"brightness",label:"Luminosité",min:-128,max:127,step:1,value:0)],note:"")
        var tx=Patch()
        tx.selectCamera("USB",caps)
        precondition(tx.format=="mjpeg" && caps.validate(tx))
        tx.fps=29.97
        tx.settings=["brightness":20]
        for proto in ["NDI","OMT"] {
            tx.proto=proto
            let raw=try JSONSerialization.data(withJSONObject:tx.command(2))
            var restored=Patch()
            restored.apply(try JSONDecoder().decode(WireRoute.self,from:raw))
            precondition(restored==tx && caps.validate(restored))
        }
        tx.select(caps.modes[1])
        precondition(tx.fps==5 && tx.format=="yuyv422")
        tx.threads=4;tx.sampling="422";tx.quality="HQ"
        let packet=try JSONSerialization.data(withJSONObject:tx.command(2))
        var verified=Patch()
        verified.apply(try JSONDecoder().decode(WireRoute.self,from:packet))
        precondition(verified==tx && verified.sample=="422")
        verified.height=2160;verified.fps=15
        precondition(abs(verified.target-157.2864)<0.001)
        verified.proto="NDI";verified.preview=true
        precondition(verified.command(0)["preview"] as? Bool == true)
        precondition(verified.command(2)["quality"]==nil)
        tx.fps=30
        precondition(!caps.validate(tx))
        tx.selectCamera("CSI",nil)
        precondition(tx.settings==nil && tx.format==nil)
        // The two stations must never reuse one another's SSH session.
        func automaticSocket(_ e:Entry) -> String {
            let args=ssh(e,interactive:false).arguments!
            precondition(args.contains("BatchMode=yes") && args.contains("StrictHostKeyChecking=yes"))
            precondition(args.contains("ControlMaster=auto") && args.contains("ClearAllForwardings=yes"))
            precondition(args.last==e.target)
            return args[args.firstIndex(of:"-S")!+1]
        }
        let pi=Entry(name:"Pi",host:"pi.local",user:"test")
        let pc=Entry(name:"PC",host:"pc.local",user:"test",windows:true)
        let socket=automaticSocket(pi)
        precondition(socket==automaticSocket(pi))
        if socket != "none" { precondition(socket != automaticSocket(pc)) }
        var links=[SSHRetry(),SSHRetry()]
        for error in ["ssh: connect to host pi.local port 22: Operation timed out",
                      "Connection refused","No route to host","Could not resolve hostname pc.local"] {
            precondition(SSHRetry.networkFailure(error))
        }
        for error in ["Permission denied", "Host key verification failed", "Cancelled", ""] {
            precondition(!SSHRetry.networkFailure(error))
        }
        precondition(links[0].next("Operation timed out")==4)
        precondition(links[0].next("Operation timed out")==8)
        precondition(links[1].next("Operation timed out")==4)
        links[0].reset()
        precondition(links[0].next("Connection closed")==4)
        links[1].pause()
        precondition(links[1].next("Connection closed")==nil)
        precondition(links[0].next("Connection closed")==8)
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
            for n in [0,1,2,4,6] {
                var route=legacy
                route.proto=proto;route.reserve=n
                let command=route.command(0)
                precondition(command["latency"] as? Int == n)
                precondition(command["sync"] as? Bool == (proto=="OMT" && n>0 && n != 6))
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
                let fixed=s.entry.patches[n]
                s.entry.patches[n].sync=true
                s.entry.patches[n].reserve=6
                precondition(!s.entry.patches[n].sync && !s.canStart(n))
                s.snapshot.adaptivePlayout=true
                precondition(s.canStart(n))
                s.snapshot.adaptivePlayout=nil
                s.entry.patches[n]=fixed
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
