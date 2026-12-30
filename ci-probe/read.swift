import AppKit
import Vision
for path in CommandLine.arguments.dropFirst() {
    guard let image = NSImage(contentsOfFile: path)?.cgImage(forProposedRect: nil, context: nil, hints: nil) else { print("cannot read", path); continue }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    try? VNImageRequestHandler(cgImage: image).perform([request])
    let words = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
    print("TEXT", (path as NSString).lastPathComponent, image.width, image.height, words.count, words.prefix(60).joined(separator: " | "))
}
