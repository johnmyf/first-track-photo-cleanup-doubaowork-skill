import ImageIO
import Foundation

// ImageIO 读取图片属性并确认整图可完整解码（Finder/预览使用同一框架）。
// 编译: swiftc verify_image.swift -o /tmp/verify_image
// 运行: /tmp/verify_image 照片.jpg

let path = CommandLine.arguments[1]
let data = try! Data(contentsOf: URL(fileURLWithPath: path)) as CFData

guard let source = CGImageSourceCreateWithData(data, nil) else {
    print("SOURCE FAIL: 无法解析图片")
    exit(1)
}

let props = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [String: Any] ?? [:]
for key in ["PixelWidth", "PixelHeight", "DPIWidth", "DPIHeight", "ProfileName", "ColorModel"] {
    print("  \(key) = \(props[key] ?? "nil")")
}

guard let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
    print("DECODE FAIL: 整图无法完整解码")
    exit(1)
}
print("  decoded: \(image.width) x \(image.height)")
