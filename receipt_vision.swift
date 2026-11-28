import Foundation
import Vision

let image = FileHandle.standardInput.readDataToEndOfFile()
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = false

do {
    let supported = try request.supportedRecognitionLanguages()
    let preferred = ["zh-Hans", "zh-Hant", "en-US", "ja-JP"].filter { supported.contains($0) }
    if !preferred.isEmpty {
        request.recognitionLanguages = preferred
    }
    try VNImageRequestHandler(data: image).perform([request])
    let lines = (request.results ?? []).compactMap { observation -> [String: Any]? in
        guard let value = observation.topCandidates(1).first?.string else { return nil }
        return [
            "text": value,
            "x": observation.boundingBox.minX,
            "y": observation.boundingBox.midY,
            "height": observation.boundingBox.height
        ]
    }
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: lines))
} catch {
    FileHandle.standardError.write(Data("Vision text recognition failed\n".utf8))
    exit(1)
}
