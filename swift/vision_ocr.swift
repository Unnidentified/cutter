// Tiny OCR helper around Apple's Vision framework.
//
// Usage: vision_ocr image1.png [image2.png ...]
// Prints a JSON object mapping each path to the recognised text.
import AppKit
import Foundation
import Vision

var results: [String: String] = [:]

for path in CommandLine.arguments.dropFirst() {
    guard let image = NSImage(contentsOfFile: path),
          let cgImage = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        results[path] = ""
        continue
    }

    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["en-US"]
    request.usesLanguageCorrection = true

    try? VNImageRequestHandler(cgImage: cgImage, options: [:]).perform([request])
    let lines = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
    results[path] = lines.joined(separator: "\n")
}

if let data = try? JSONSerialization.data(withJSONObject: results),
   let json = String(data: data, encoding: .utf8) {
    print(json)
}
