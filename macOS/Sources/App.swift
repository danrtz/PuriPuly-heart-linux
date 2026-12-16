import SwiftUI

@MainActor final class HeartDelegate: NSObject, NSApplicationDelegate {
    let studio = Studio()
    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)
        studio.start()
        if studio.preview {
            Task {
                #if PURI_FIXTURES
                    await studio.showcase()
                #else
                    for _ in 0..<300 {
                        if studio.mounted && studio.ready { break }
                        try? await Task.sleep(for: .milliseconds(100))
                    }
                    studio.desktop.send(["kind": "capture", "source": "Startup"])
                    for _ in 0..<100 {
                        if studio.saved == "Startup" { break }
                        try? await Task.sleep(for: .milliseconds(100))
                    }
                    NSApp.terminate(nil)
                #endif
            }
        }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        studio.reveal()
        return false
    }
}

@main struct PuriPuly: App {
    @NSApplicationDelegateAdaptor(HeartDelegate.self) private var delegate
    var studio: Studio { delegate.studio }
    var body: some Scene {
        MenuBarExtra("PuriPuly Heart", systemImage: studio.live ? "heart.fill" : "heart") {
            Button("Open PuriPuly Heart") { studio.reveal() }
            if studio.live {
                Button("Stop audio") { studio.stop() }
            } else {
                Button("Start selected audio") { Task { await studio.begin() } }
                    .disabled(
                        !studio.ready || !(studio.mic || studio.playback))
            }
            Divider()
            Button(studio.floating ? "Hide captions" : "Float captions") { studio.showPanel() }
            if studio.floating {
                Button(studio.unlocked ? "Lock captions" : "Unlock captions") { studio.lock() }
            }
            if studio.osc { Button("Stop sending to VRChat") { studio.osc = false } }
            Button("Settings…") { studio.showSettings = true }
            Divider()
            Button("Quit PuriPuly Heart") { NSApp.terminate(nil) }.keyboardShortcut("q")
        }
    }
}

struct SettingsContent: View {
    let studio: Studio
    var body: some View {
        PreferencesView(studio: studio)
            .preferredColorScheme(studio.prefs.colorScheme)
            .tint(Color.heartStrong)
    }
}

extension Studio {
    func presentSettings() {
        if settingsWindow == nil {
            let win = NSWindow(
                contentRect: NSRect(x: 0, y: 0, width: 590, height: 560), styleMask: [.titled, .closable],
                backing: .buffered, defer: false)
            win.title = "PuriPuly Heart"
            win.isReleasedWhenClosed = false
            win.center()
            settingsWindow = win
        }
        if settingsWindow?.isVisible == false {
            settingsWindow?.contentView = NSHostingView(rootView: SettingsContent(studio: self))
        }
        NSApp.activate(ignoringOtherApps: true)
        settingsWindow?.makeKeyAndOrderFront(nil)
    }

    func reveal() {
        desktop.send(["kind": "reveal"])
        if let desktopPID { NSRunningApplication(processIdentifier: desktopPID)?.activate() }
    }

    var isDark: Bool {
        if let scheme = prefs.colorScheme { return scheme == .dark }
        return NSApp.effectiveAppearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua
    }

    func observeDesktop() {
        withObservationTracking {
            sync()
        } onChange: { [weak self] in
            Task { @MainActor in self?.observeDesktop() }
        }
    }

    func sync() {
        guard mounted else { return }
        desktop.send([
            "kind": "sync", "dark": isDark, "unlocked": unlocked, "captions": floating,
            "talk": live && mic, "listen": live && playback, "trans": translating,
            "ready": ready && !requesting, "codes": [prefs.me, prefs.outgoing, prefs.peer, prefs.incoming],
            "issue": issue, "stage": stage, "route": route, "mode": mode, "assist": prefs.assist,
            "adaptive": prefs.level == "adaptive",
            "step": steps[prefs.peer.hasPrefix("zh") ? "zh" : prefs.peer] ?? 0,
            "readings": prefs.readings, "font": prefs.font, "osc": osc, "cloud": cloud,
        ])
    }

    func startDesktop() {
        desktop.receive = { [weak self] e in self?.intent(e) }
        desktop.exit = { [weak self] in
            guard let self else { return }
            if !mounted { desktopError() }
            NSApp.terminate(nil)
        }
        do { try desktop.start(size: "", desktop: true) } catch {
            desktopError()
            NSApp.terminate(nil)
        }
        DistributedNotificationCenter.default().addObserver(
            forName: Notification.Name("AppleInterfaceThemeChangedNotification"), object: nil, queue: .main
        ) { [weak self] _ in
            Task { @MainActor in self?.sync() }
        }
    }

    func desktopError() {
        if preview {
            print("Desktop failed to start")
            return
        }
        let alert = NSAlert()
        alert.messageText = "PuriPuly Heart couldn’t open its window."
        alert.informativeText = "Reopen the app. If the problem persists, rebuild the bundled desktop client."
        alert.runModal()
    }

    func intent(_ event: Event) {
        switch event.kind {
        case "quit": NSApp.terminate(nil)
        case "window": desktopPID = event.seq.flatMap { Int32(exactly: $0) }
        case "mounted":
            languages = Set(event.codes ?? [])
            mounted = true
            observeDesktop()
        case "settings": showSettings = true
        case "talk", "listen":
            let mine = event.kind == "talk"
            if let value = event.flag, value != (live && (mine ? mic : playback)) {
                Task {
                    await toggleLane(mine: mine)
                    sync()
                }
            }
        case "trans":
            if let value = event.flag { translating = value }
        case "captions":
            if let value = event.flag, value != floating { showPanel() }
        case "languages":
            guard let c = event.codes, c.count == 4, c.allSatisfy({ languages.contains($0) }) else {
                sync()
                return
            }
            var new = prefs
            (new.me, new.outgoing, new.peer, new.incoming) = (c[0], c[1], c[2], c[3])
            prefs = new
        case "type":
            if ready {
                type(event.source ?? "", peer: false)
            } else {
                issue = "Please wait for the engine and try again."
            }
        case "theme": prefs.theme = isDark ? "Light" : "Dark"
        case "clear": clear()
        case "lock": lock()
        case "enableAssist": prefs.assist = true
        case "explain":
            if let selected = options.first(where: { $0.text == event.source }) { explain(selected) }
        case "adjust":
            if let delta = event.seq, [-1, 1].contains(delta) { adjust(delta) }
        case "dismiss": issue = ""
        case "saved": if preview { saved = event.source ?? "" }
        case "uiError": issue = "Couldn’t refresh the window. Try switching tabs."
        default: break
        }
    }
}
