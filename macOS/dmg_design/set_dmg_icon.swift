import AppKit

let arguments = CommandLine.arguments
guard arguments.count == 3,
      let icon = NSImage(contentsOfFile: arguments[1]),
      NSWorkspace.shared.setIcon(icon, forFile: arguments[2], options: []) else {
    fputs("无法设置 DMG 文件图标\n", stderr)
    exit(1)
}
