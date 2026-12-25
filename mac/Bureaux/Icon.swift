import AppKit

// Draw at the final pixel size so the small Dock and Finder icons can use
// heavier strokes without changing the proportions of the Retina artwork.
func color(_ hex: Int) -> NSColor {
    NSColor(srgbRed: CGFloat(hex >> 16) / 255, green: CGFloat(hex >> 8 & 255) / 255,
            blue: CGFloat(hex & 255) / 255, alpha: 1)
}

func drawIcon(pixels: Int) -> Data {
    let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels,
        bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
        colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)!
    let context = NSGraphicsContext.current!.cgContext
    let scale = CGFloat(pixels) / 1024
    context.scaleBy(x: scale, y: scale)
    let small = pixels <= 32
    let ink = color(0x062039)
    let mint = color(0x57FCD0)
    let white = color(0xF5FCFF)
    func rect(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ r: CGFloat) -> NSBezierPath {
        NSBezierPath(roundedRect: NSRect(x: x, y: y, width: w, height: h), xRadius: r, yRadius: r)
    }
    func gradient(_ shape: NSBezierPath, _ base: NSColor, _ top: NSColor) {
        NSGradient(starting: base, ending: top)!.draw(in: shape, angle: 66)
    }
    let tile = rect(90, 90, 844, 844, 194)
    gradient(tile, color(0x061831), color(0x0B697A))
    if !small {
        white.withAlphaComponent(0.15).setStroke()
        tile.lineWidth = 3
        tile.stroke()
    }

    func monitor(x: CGFloat, y: CGFloat, frame: NSColor, front: Bool) {
        let w: CGFloat = 460, h: CGFloat = 328
        let bezel: CGFloat = small ? 48 : 34
        let cy = y - 78
        let cx = x + w / 2
        let shell = rect(x, y, w, h, 60)
        if front {
            ink.setStroke()
            shell.lineWidth = small ? 54 : 38
            shell.stroke()
        }
        frame.setFill()
        if front {
            rect(cx - 31, cy, 62, 92, 12).fill()
            rect(cx - 110, cy - 10, 220, small ? 46 : 34, 17).fill()
        }
        shell.fill()
        let screen = rect(x + bezel, y + bezel, w - 2 * bezel, h - 2 * bezel, 28)
        gradient(screen, ink, color(front ? 0x104862 : 0x0B5968))
    }
    monitor(x: 194, y: 465, frame: mint, front: false)
    monitor(x: 370, y: 319, frame: white, front: true)

    // A broad pointer stays legible at menu size.
    let arrow = NSBezierPath()
    arrow.move(to: NSPoint(x: 527, y: 574))
    for (x, y) in [(548, 408), (593, 451), (643, 389), (680, 418),
                   (630, 479), (692, 494)] {
        arrow.line(to: NSPoint(x: x, y: y))
    }
    arrow.close()
    arrow.lineJoinStyle = .round
    arrow.lineWidth = small ? 14 : 10
    mint.set()
    arrow.fill()
    arrow.stroke()
    return bitmap.representation(using: .png, properties: [:])!
}

let root = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
for size in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let suffix = scale == 1 ? "" : "@2x"
        let filename = "icon_\(size)x\(size)\(suffix).png"
        try drawIcon(pixels: size * scale).write(to: root.appendingPathComponent(filename))
    }
}
