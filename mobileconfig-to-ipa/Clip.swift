import SwiftUI
import WebKit

@main
struct ClipApp: App {
    private let info = Bundle.main.infoDictionary ?? [:]

    var body: some Scene {
        WindowGroup {
            if let address = info["ClipURL"] as? String, let url = URL(string: address) {
                Browser(url: url, full: info["FullScreen"] as? Bool ?? false)
            } else {
                Text("Invalid Web Clip URL")
            }
        }
    }
}

struct Browser: View {
    let url: URL
    let full: Bool
    @State private var web = WKWebView()

    var body: some View {
        VStack(spacing: 0) {
            WebPage(web: web, url: url)
            if !full {
                HStack {
                    Button("Back") { web.goBack() }
                    Spacer()
                    Button("Reload") { web.reload() }
                    Spacer()
                    Button("Forward") { web.goForward() }
                }.padding()
            }
        }
        .statusBar(hidden: full)
    }
}

struct WebPage: UIViewRepresentable {
    let web: WKWebView
    let url: URL

    func makeUIView(context: Context) -> WKWebView {
        web.allowsBackForwardNavigationGestures = true
        web.load(URLRequest(url: url))
        return web
    }

    func updateUIView(_ view: WKWebView, context: Context) {}
}
