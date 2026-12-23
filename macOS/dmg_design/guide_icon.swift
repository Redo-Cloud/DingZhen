import AppKit
// Stable Finder icon on the packaged copy only. Leave the PDF data fork intact.
func color(_ h:Int)->NSColor {
    NSColor(srgbRed:CGFloat(h>>16)/255,green:CGFloat((h>>8)&255)/255,blue:CGFloat(h&255)/255,alpha:1)
}
let img = NSImage(size:NSSize(width:512,height:512),flipped:false){ _ in
    let path = NSBezierPath()
    path.move(to:NSPoint(x:82,y:74))
    path.curve(to:NSPoint(x:122,y:34),controlPoint1:NSPoint(x:82,y:49), controlPoint2:NSPoint(x:97,y:34))
    path.line(to:NSPoint(x:390,y:34))
    path.curve(to:NSPoint(x:430,y:74),controlPoint1:NSPoint(x:415,y:34),controlPoint2:NSPoint(x:430,y:49))
    path.line(to:NSPoint(x:430,y:365))
    path.line(to:NSPoint(x:317,y:478))
    path.line(to:NSPoint(x:122,y:478))
    path.curve(to:NSPoint(x:82,y:438),controlPoint1:NSPoint(x:97,y:478),controlPoint2:NSPoint(x:82,y:463))
    path.close()
    NSGraphicsContext.saveGraphicsState()
    let shadow=NSShadow()
    shadow.shadowOffset = NSSize(width:0,height:-9)
    shadow.shadowBlurRadius=16
    shadow.shadowColor=color(0x123A76).withAlphaComponent(0.22)
    shadow.set()
    NSColor.white.setFill()
    path.fill()
    NSGraphicsContext.restoreGraphicsState()
    color(0xB1C9EA).setStroke()
    path.lineWidth=4
    path.stroke()
    let fold=NSBezierPath()
    fold.move(to:NSPoint(x:317,y:478))
    fold.line(to:NSPoint(x:317,y:395))
    fold.curve(to:NSPoint(x:347,y:365),controlPoint1:NSPoint(x:317,y:375),controlPoint2:NSPoint(x:327,y:365))
    fold.line(to:NSPoint(x:430,y:365))
    fold.close()
    color(0xC9E0FF).setFill()
    fold.fill()
    guard let logo = NSImage(contentsOfFile: CommandLine.arguments[2]) else { return false }
    logo.draw(in: NSRect(x:164,y:213,width:154,height:154), from:.zero,
              operation:.sourceOver, fraction:1)
    let badge=NSBezierPath(roundedRect:NSRect(x:47,y:72,width:289,height:128),xRadius:25,yRadius:25)
    NSGradient(starting:color(0x0751DB),ending:color(0x318BFF))!.draw(in:badge,angle:80)
    let txt=NSAttributedString(string:"PDF",attributes:[.font:NSFont.systemFont(ofSize:89,weight:.bold),.foregroundColor:NSColor.white])
    txt.draw(at:NSPoint(x:191.5-txt.size().width/2,y:138-txt.size().height/2))
    return true
}
guard NSWorkspace.shared.setIcon(img,forFile:CommandLine.arguments[1],options:[]) else {exit(1)}
