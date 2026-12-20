import AppKit
import Foundation

// Renders static/app_icon.svg, the source of the logo, into all sizes of the macOS app icon.
// Run from the repository root: swift icon_generator.swift

let svgPath = "static/app_icon.svg"
guard let logo = NSImage(contentsOfFile: svgPath) else {
    print("Failed to load \(svgPath)")
    exit(1)
}

func createIconBitmap(pixelSize: Int) -> NSBitmapImageRep {
    let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil,
        pixelsWide: pixelSize,
        pixelsHigh: pixelSize,
        bitsPerSample: 8,
        samplesPerPixel: 4,
        hasAlpha: true,
        isPlanar: false,
        colorSpaceName: .deviceRGB,
        bytesPerRow: 0,
        bitsPerPixel: 0
    )!

    let size = CGFloat(pixelSize)
    let scale = size / 512.0

    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    NSGraphicsContext.current?.imageInterpolation = .high

    let shadow = NSShadow()
    shadow.shadowColor = NSColor.black.withAlphaComponent(0.28)
    shadow.shadowOffset = NSSize(width: 0, height: -8.0 * scale)
    shadow.shadowBlurRadius = 16.0 * scale
    shadow.set()
    logo.draw(in: NSRect(x: 0, y: 0, width: size, height: size))

    return rep
}

func savePNG(rep: NSBitmapImageRep, path: String) -> Bool {
    guard let pngData = rep.representation(using: .png, properties: [:]) else {
        return false
    }
    do {
        try pngData.write(to: URL(fileURLWithPath: path))
        return true
    } catch {
        print("Failed to write to \(path): \(error)")
        return false
    }
}

// Generate all macOS icon sizes
let iconsetDir = "AppIcon.iconset"
let fileManager = FileManager.default

do {
    if fileManager.fileExists(atPath: iconsetDir) {
        try fileManager.removeItem(atPath: iconsetDir)
    }
    try fileManager.createDirectory(atPath: iconsetDir, withIntermediateDirectories: true, attributes: nil)
} catch {
    print("Failed to create \(iconsetDir) directory: \(error)")
    exit(1)
}

let sizes: [(String, Int)] = [
    ("icon_16x16.png", 16),
    ("icon_16x16@2x.png", 32),
    ("icon_32x32.png", 32),
    ("icon_32x32@2x.png", 64),
    ("icon_128x128.png", 128),
    ("icon_128x128@2x.png", 256),
    ("icon_256x256.png", 256),
    ("icon_256x256@2x.png", 512),
    ("icon_512x512.png", 512),
    ("icon_512x512@2x.png", 1024)
]

print("🎨 Generating NFL Fantasy HUD App Icon...")
for (name, pixelSize) in sizes {
    let rep = createIconBitmap(pixelSize: pixelSize)
    let path = "\(iconsetDir)/\(name)"
    if !savePNG(rep: rep, path: path) {
        print("Failed to save \(path)")
        exit(1)
    }
}

// Also save 512x512 for static web asset
let webRep = createIconBitmap(pixelSize: 512)
_ = savePNG(rep: webRep, path: "static/app_icon.png")

print("✅ App Icon PNGs successfully generated.")

// Automatically run iconutil to generate AppIcon.icns
let iconutilProcess = Process()
iconutilProcess.executableURL = URL(fileURLWithPath: "/usr/bin/iconutil")
iconutilProcess.arguments = ["-c", "icns", iconsetDir, "-o", "AppIcon.icns"]
do {
    try iconutilProcess.run()
    iconutilProcess.waitUntilExit()
    if iconutilProcess.terminationStatus == 0 {
        print("✅ Generated AppIcon.icns successfully.")
        
        // Copy to Mac app bundle if it exists
        let macAppResources = "NFL Fantasy HUD.app/Contents/Resources/AppIcon.icns"
        if fileManager.fileExists(atPath: "NFL Fantasy HUD.app/Contents/Resources") {
            try? fileManager.removeItem(atPath: macAppResources)
            try? fileManager.copyItem(atPath: "AppIcon.icns", toPath: macAppResources)
            print("✅ Copied AppIcon.icns to macOS App Bundle.")
        }
    } else {
        print("⚠️ iconutil exited with code \(iconutilProcess.terminationStatus)")
    }
} catch {
    print("⚠️ Failed to run iconutil: \(error)")
}
