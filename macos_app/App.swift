import Cocoa
import WebKit

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, NSWindowDelegate {
    private var window: NSWindow!
    private var webView: WKWebView!
    private var serverProcess: Process?
    private var serverURL: URL?
    private var isPageLoaded = false
    private var pendingFile: (dir: String, name: String)?

    func applicationDidFinishLaunching(_ notification: Notification) {
        setupMainMenu()
        setupWindow()
        startServer()
    }

    func applicationWillTerminate(_ notification: Notification) {
        serverProcess?.terminate()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }

    func application(_ application: NSApplication, open urls: [URL]) {
        guard let url = urls.first(where: { $0.isFileURL }) else { return }
        handleOpenFileURL(url)
    }

    func application(_ sender: NSApplication, openFile filename: String) -> Bool {
        handleOpenFileURL(URL(fileURLWithPath: filename))
        return true
    }

    private func handleOpenFileURL(_ url: URL) {
        let standardized = url.standardizedFileURL
        let dir = standardized.deletingLastPathComponent().path
        let name = standardized.lastPathComponent
        pendingFile = (dir, name)
        if isPageLoaded {
            dispatchPendingFile()
        }
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func dispatchPendingFile() {
        guard let file = pendingFile, isPageLoaded else { return }
        pendingFile = nil
        let dirJSON = jsonLiteral(file.dir)
        let nameJSON = jsonLiteral(file.name)
        let js = "if (window.openExternalFile) { window.openExternalFile(\(dirJSON), \(nameJSON)); } else { window.__pendingOpenFile = { dir: \(dirJSON), name: \(nameJSON) }; }"
        webView.evaluateJavaScript(js, completionHandler: nil)
    }

    private func jsonLiteral(_ value: String) -> String {
        guard let data = try? JSONSerialization.data(withJSONObject: [value]),
              let str = String(data: data, encoding: .utf8),
              str.count >= 2 else {
            return "\"\""
        }
        return String(str.dropFirst().dropLast())
    }

    private func setupWindow() {
        let frame = NSRect(x: 0, y: 0, width: 1180, height: 800)
        window = NSWindow(
            contentRect: frame,
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = "松页"
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        // Dynamic system color follows macOS Light/Dark appearance automatically (including sunset/sunrise).
        window.backgroundColor = NSColor(name: nil) { appearance in
            let dark = appearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
            return dark
                ? NSColor(srgbRed: 0.106, green: 0.114, blue: 0.133, alpha: 1) // #1b1d22
                : NSColor(srgbRed: 0.882, green: 0.922, blue: 0.863, alpha: 1) // #e1ebdc
        }
        window.center()
        window.setFrameAutosaveName("NovelMarkdownEditorMain")
        window.delegate = self

        let config = WKWebViewConfiguration()
        webView = WKWebView(frame: frame, configuration: config)
        webView.navigationDelegate = self
        webView.autoresizingMask = [.width, .height]
        window.contentView = webView
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func startServer() {
        guard let serverScript = Bundle.main.path(forResource: "server", ofType: "py") else {
            showAlert("找不到内置 server.py")
            return
        }

        let appSupport = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first!
        let dataDir = appSupport.appendingPathComponent("小说Markdown编辑器", isDirectory: true)
        try? FileManager.default.createDirectory(at: dataDir, withIntermediateDirectories: true)

        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        proc.arguments = [serverScript, "--no-open"]

        var env = ProcessInfo.processInfo.environment
        env["PORT"] = "0"
        env["NOVEL_EDITOR_DATA_DIR"] = dataDir.path
        proc.environment = env

        let pipe = Pipe()
        proc.standardOutput = pipe
        proc.standardError = pipe
        serverProcess = proc

        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let handle = pipe.fileHandleForReading
            var buffer = Data()
            while true {
                let chunk = handle.availableData
                if chunk.isEmpty { break }
                buffer.append(chunk)
                if let text = String(data: buffer, encoding: .utf8),
                   let range = text.range(of: #"http://127\.0\.0\.1:\d+/"#, options: .regularExpression) {
                    let urlStr = String(text[range])
                    DispatchQueue.main.async {
                        guard let self, let url = URL(string: urlStr) else { return }
                        self.serverURL = url
                        self.webView.load(URLRequest(url: url))
                    }
                    break
                }
            }
        }

        do {
            try proc.run()
        } catch {
            showAlert("启动本地服务失败: \(error.localizedDescription)")
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        isPageLoaded = true
        dispatchPendingFile()
    }

    private func showAlert(_ msg: String) {
        let alert = NSAlert()
        alert.messageText = "启动失败"
        alert.informativeText = msg
        alert.runModal()
    }

    private func setupMainMenu() {
        let mainMenu = NSMenu()

        let appMenuItem = NSMenuItem()
        mainMenu.addItem(appMenuItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "退出 松页", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appMenuItem.submenu = appMenu

        let editMenuItem = NSMenuItem()
        mainMenu.addItem(editMenuItem)
        let editMenu = NSMenu(title: "编辑")
        editMenu.addItem(withTitle: "撤销", action: Selector(("undo:")), keyEquivalent: "z")
        let redoItem = NSMenuItem(title: "重做", action: Selector(("redo:")), keyEquivalent: "Z")
        redoItem.keyEquivalentModifierMask = [.command, .shift]
        editMenu.addItem(redoItem)
        editMenu.addItem(NSMenuItem.separator())
        editMenu.addItem(withTitle: "剪切", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "拷贝", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "粘贴", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editMenuItem.submenu = editMenu

        let windowMenuItem = NSMenuItem()
        mainMenu.addItem(windowMenuItem)
        let windowMenu = NSMenu(title: "窗口")
        windowMenu.addItem(withTitle: "最小化", action: #selector(NSWindow.miniaturize(_:)), keyEquivalent: "m")
        windowMenu.addItem(withTitle: "关闭窗口", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        windowMenuItem.submenu = windowMenu

        NSApp.mainMenu = mainMenu
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.setActivationPolicy(.regular)
app.delegate = delegate
app.run()
