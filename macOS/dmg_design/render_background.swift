import AppKit
// Finder content size in points. Render separately at both backing scales.
let W = 700, H = 476
let out = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
func rgb(_ hex: Int, _ alpha: CGFloat = 1) -> NSColor {
    NSColor(srgbRed: CGFloat((hex >> 16) & 255) / 255, green: CGFloat((hex >> 8) & 255) / 255, blue: CGFloat(hex & 255) / 255, alpha: alpha)
}
func centerText(_ string: String, _ size: CGFloat, _ weight: NSFont.Weight, _ y: CGFloat, _ color: Int, left: CGFloat? = nil) {
    let str = NSAttributedString(string: string, attributes: [
        .font: NSFont.systemFont(ofSize: size, weight: weight),
        .foregroundColor: rgb(color)])
    let s = str.size()
    str.draw(at: NSPoint(x: left ?? round((350 - s.width/2)*2)/2, y: round(y - s.height/2)))
}
func draw() {
    NSGradient(colors: [rgb(0xF6FAFF),rgb(0xFFFFFF),rgb(0xEDF5FF)])!.draw(in: NSRect(x:0,y:0,width:700,height:476), angle:90)
    // Keep the drag target and the optional guide in separate visual groups.
    let panel = NSBezierPath(roundedRect: NSRect(x:48,y:282,width:604,height:157), xRadius:22,yRadius:22)
    rgb(0xEAF3FF).setFill()
    panel.fill()
    rgb(0xD8E8FD).setStroke()
    panel.lineWidth = 1
    panel.stroke()
    let divider = NSBezierPath()
    divider.move(to: NSPoint(x:291.5,y:321))
    divider.line(to: NSPoint(x:291.5,y:399))
    rgb(0xC5DDF9).setStroke()
    divider.stroke()
    centerText("安装指南", 21, .semibold, 341, 0x142F58, left:334)
    centerText("双击左侧 PDF，跟着图示安装盯帧。", 15, .regular, 378, 0x455F80, left:334)
    guard let logo = NSImage(contentsOfFile: CommandLine.arguments[4]) else { exit(1) }
    logo.draw(in: NSRect(x:337,y:12,width:26,height:26), from:.zero, operation:.sourceOver,
              fraction:1, respectFlipped:true, hints:[.interpolation:NSImageInterpolation.high])
    centerText(CommandLine.arguments[2], 26, .semibold, 60, 0x13213C)
    centerText("将左侧的盯帧拖入右侧 Applications 文件夹", 15, .regular, 97, 0x465B77)
    centerText(CommandLine.arguments[3], 12, .medium, 29, 0x526E94, left:607)
    let y: CGFloat = 186
    let arrow = NSBezierPath()
    arrow.lineWidth = 3.5
    arrow.lineCapStyle = .round
    arrow.lineJoinStyle = .round
    arrow.move(to: NSPoint(x:318,y:y))
    arrow.line(to: NSPoint(x:391,y:y))
    arrow.move(to: NSPoint(x:379,y:y-12))
    arrow.line(to: NSPoint(x:391,y:y))
    arrow.line(to: NSPoint(x:379,y:y+12))
    rgb(0x1A74F6).setStroke()
    arrow.stroke()
    for (i,c) in [0xABD7FF,0x58AAFF].enumerated() {
        rgb(c).setFill()
        NSBezierPath(ovalIn:NSRect(x:296.25+CGFloat(i)*10,y:y-1.75,width:3.5,height:3.5)).fill()
    }
}
for scale in [1,2] {
    let rep = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:W*scale,pixelsHigh:H*scale,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
    let ctx = NSGraphicsContext(bitmapImageRep:rep)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(cgContext:ctx.cgContext,flipped:true)
    ctx.cgContext.translateBy(x:0,y:CGFloat(H*scale))
    ctx.cgContext.scaleBy(x:CGFloat(scale),y: -CGFloat(scale))
    draw()
    NSGraphicsContext.restoreGraphicsState()
    rep.size = NSSize(width:W,height:H)
    let data = rep.representation(using:.tiff,properties:[.compressionMethod:NSBitmapImageRep.TIFFCompression.lzw.rawValue])!
    try data.write(to:out.appendingPathComponent("bg-\(scale).tiff"))
}
