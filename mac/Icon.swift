import AppKit
let root=URL(fileURLWithPath:CommandLine.arguments[1])
for size in [16,32,128,256,512] {
    for scale in [1,2] {
        let w=size*scale
        let rep=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:w,pixelsHigh:w,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current=NSGraphicsContext(bitmapImageRep:rep)!
        let ctx=NSGraphicsContext.current!.cgContext
        ctx.scaleBy(x:CGFloat(w)/1024,y:CGFloat(w)/1024)
        let bg=NSBezierPath(roundedRect:NSRect(x:90,y:90,width:844,height:844),xRadius:194,yRadius:194)
        let dark=NSColor(srgbRed:0.018,green:0.092,blue:0.14,alpha:1)
        let light=NSColor(srgbRed:0.04,green:0.30,blue:0.32,alpha:1)
        NSGradient(starting:dark,ending:light)!.draw(in:bg,angle:73)
        let mint=NSColor(srgbRed:0.34,green:0.99,blue:0.81,alpha:1)
        let p=NSBezierPath()
        p.lineWidth=44;p.lineCapStyle = .round
        for x in [CGFloat(262),512,762] {
            p.move(to:NSPoint(x:512,y:731))
            p.curve(to:NSPoint(x:x,y:342),controlPoint1:NSPoint(x:512,y:474),controlPoint2:NSPoint(x:x,y:571))
        }
        mint.setStroke();p.stroke()
        func node(_ x:CGFloat,_ y:CGFloat,_ color:NSColor){
            let path=NSBezierPath(roundedRect:NSRect(x:x-89,y:y-73,width:178,height:146),xRadius:39,yRadius:39)
            dark.setFill();path.fill();path.lineWidth=35;color.setStroke();path.stroke()
        }
        for x in [CGFloat(262),512,762] { node(x,319,mint) }
        node(512,714,.white)
        NSGraphicsContext.restoreGraphicsState()
        let suffix=scale==1 ? "" : "@2x"
        try rep.representation(using:.png,properties:[:])!.write(to:root.appendingPathComponent("icon_\(size)x\(size)\(suffix).png"))
    }
}
