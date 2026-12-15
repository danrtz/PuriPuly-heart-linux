import SwiftUI

@main struct PuriPuly: App {
    @State private var studio = Studio()
    @Environment(\.openWindow) var openWindow

    var body: some Scene {
        Window("PuriPuly Heart",id:"home") {
            ZStack {
                Paper()
                if studio.welcome { Welcome(studio:studio) }
                else { Dashboard(studio:studio) }
            }
            .frame(minWidth:910,minHeight:550)
            .tint(Color.rose)
            .preferredColorScheme(studio.prefs.colorScheme)
            .sheet(isPresented:$studio.showSettings) { PreferencesView(studio:studio).preferredColorScheme(studio.prefs.colorScheme) }
            .task {
                studio.start()
                if studio.preview { await studio.showcase() }
            }
        }
        .defaultSize(width:1090,height:746)
        .commands {
            CommandGroup(replacing:.appSettings) {
                Button("Settings…") { reveal(); studio.showSettings = true }.keyboardShortcut(",",modifiers:.command)
            }
            CommandMenu("Conversation") {
                Button(studio.floating ? "Hide captions":"Float captions") { studio.showPanel() }.keyboardShortcut("f",modifiers:[.option,.command])
                Button(studio.unlocked ? "Lock captions":"Unlock captions") { studio.lock() }.disabled(!studio.floating)
                Divider()
                Button("Japanese sample") { studio.fixture("ja") }.disabled(studio.live || studio.sample || !studio.ready)
                Button("English sample") { studio.fixture("en") }.disabled(studio.live || studio.sample || !studio.ready)
            }
        }
        MenuBarExtra("PuriPuly Heart",systemImage:studio.live ? "heart.fill":"heart") {
            Button("Open PuriPuly Heart") { reveal() }
            Button(studio.live ? "Stop listening":"Start listening") {
                if studio.live { studio.stop() } else { Task { await studio.begin() } }
            }.disabled(studio.welcome || !studio.ready || studio.sample)
            Divider()
            Button(studio.floating ? "Hide captions":"Float captions") { studio.showPanel() }
            if studio.floating { Button(studio.unlocked ? "Lock captions":"Unlock captions") { studio.lock() } }
            if studio.osc { Button("Stop sending to VRChat") { studio.osc = false } }
            Button("Settings…") { reveal(); studio.showSettings = true }
            Divider()
            Button("Quit PuriPuly Heart") { NSApp.terminate(nil) }.keyboardShortcut("q")
        }
    }
    func reveal() {
        openWindow(id:"home")
        NSApp.activate(ignoringOtherApps:true)
    }
}
