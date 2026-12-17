// Lê o texto das imagens com o Vision do macOS e conta o texto miúdo (bloco de créditos, logos,
// prêmios): é o que distingue o cartaz de cinema da arte de divulgação.
// Saída, uma linha por imagem: caminho <tab> trechos miúdos <tab> letras miúdas <tab> trechos no total
import Foundation
import Vision
import AppKit

for caminho in CommandLine.arguments.dropFirst() {
    guard let img = NSImage(contentsOfFile: caminho),
          let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        print("\(caminho)\t-1\t-1\t-1"); continue
    }
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.usesLanguageCorrection = false
    req.minimumTextHeight = 0.004
    try? VNImageRequestHandler(cgImage: cg, options: [:]).perform([req])
    var miudo = 0, letras = 0
    for o in req.results ?? [] where o.boundingBox.height < 0.022 {
        miudo += 1
        letras += (o.topCandidates(1).first?.string ?? "").count
    }
    print("\(caminho)\t\(miudo)\t\(letras)\t\((req.results ?? []).count)")
    fflush(stdout)
}
