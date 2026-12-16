import AVFoundation
import AppKit

extension Studio {
    func fixture(_ lang: String) {
        guard !live, ready, preview, let root = validationDirectory else { return }
        stage = "Recognizing speech…"
        translating = true
        do {
            let audio = try AVAudioFile(
                forReading: URL(fileURLWithPath: root).appending(path: "fixtures/\(lang).wav"))
            guard
                let b = AVAudioPCMBuffer(
                    pcmFormat: audio.processingFormat, frameCapacity: AVAudioFrameCount(audio.length))
            else { throw HeartError("Missing fixture.") }
            try audio.read(into: b)
            guard let f = b.floatChannelData?[0] else { throw HeartError("Could not read fixture.") }
            var data = Data(bytes: f, count: Int(b.frameLength) * 4)
            data.append(Data(count: 32768))
            for i in stride(from: 0, to: data.count, by: 8192) {
                engine.send([
                    "cmd": "audio", "origin": "fixture", "channel": lang == "en" ? "self" : "peer",
                    "pcm": data[i..<min(i + 8192, data.count)].base64EncodedString(),
                ])
            }
        } catch {
            issue = error.localizedDescription
            stage = ""
        }
    }

    func showcase() async {
        guard let path = ProcessInfo.processInfo.environment["PURI_QA_DIR"], preview else { return }
        let dir = URL(fileURLWithPath: path)
        func log(_ text: String) { FileHandle.standardOutput.write(Data((text + "\n").utf8)) }
        func wait(_ seconds: Double) async {
            try? await Task.sleep(for: .milliseconds(Int(seconds * 1000)))
        }
        func until(_ condition: () -> Bool) async {
            for _ in 0..<400 {
                if condition() { return }
                await wait(0.1)
            }
            log("Timeout \(stage) \(issue)")
        }
        func capture(_ name: String, _ window: NSWindow?) async {
            await wait(0.7)
            guard let view = window?.contentView,
                let bitmap = view.bitmapImageRepForCachingDisplay(in: view.bounds)
            else {
                log("Missing window \(name)")
                return
            }
            view.cacheDisplay(in: view.bounds, to: bitmap)
            try? bitmap.representation(using: .png, properties: [:])?.write(
                to: dir.appending(path: name + ".png"))
            log("Saved \(name) \(bitmap.pixelsWide)x\(bitmap.pixelsHigh)")
        }
        func snap(_ name: String) async {
            await wait(0.45)
            saved = ""
            desktop.send(["kind": "capture", "source": name])
            await until { saved == name }
            log("Saved \(saved)")
        }
        func travel(_ index: Int) { desktop.send(["kind": "travel", "seq": index]) }
        await until { ready && mounted }
        guard ready && mounted else {
            NSApp.terminate(nil)
            return
        }
        await snap("Startup")
        for lang in ["ja", "en"] {
            if lang == "en" { clear() }
            let count = history.count
            fixture(lang)
            await until { history.count > count && stage.isEmpty }
            log("Fixture \(lang) \(current?.data.source ?? "-") -> \(current?.data.target ?? "-")")
        }
        type("一緒に遊びませんか？", peer: true)
        await until { !options.isEmpty && history.count >= 2 }
        await wait(1)
        log("Replies \(options.count)")
        await snap("Dashboard")
        travel(1)
        await snap("Conversation")
        prefs.theme = "Dark"
        await snap("Dark")
        travel(0)
        await snap("Dashboard Dark")
        showPanel()
        await capture(
            "Floating", NSApp.windows.first { $0 is NSPanel && $0.isVisible && $0.level == .floating })
        lock()
        log("Caption locked \(!unlocked)")
        lock()
        showPanel()
        if let first = options.first {
            adjust(-1)
            explain(first)
            await until { !detail.isEmpty && !detail.contains("Looking up") }
            log("Study \(detail) \(steps)")
        }
        travel(3)
        await snap("About")
        travel(1)
        showSettings = true
        await wait(1)
        await capture("Settings", settingsWindow)
        showSettings = false
        prefs.peer = "zh"
        type("你好，欢迎来到这个世界！", peer: true)
        await until { current?.data.sourceLang == "zh" }
        log("Mandarin \(current?.data.first?.map(\.reading) ?? [])")
        prefs.peer = "ko"
        type("안녕하세요. 반갑습니다.", peer: true)
        await until { current?.data.sourceLang == "ko" }
        log("Korean \(current?.data.first?.map(\.reading) ?? [])")
        await snap("Readings")
        prefs.peer = "ja"
        type(String(repeating: "今日はいい天気ですね。東京の駅で会いましょう。", count: 6), peer: true)
        await until { (current?.data.source?.count ?? 0) > 120 }
        await snap("Long")
        desktop.send(["kind": "fold"])
        await snap("Collapsed")
        translating = false
        type("Good evening.", peer: false)
        await until { current?.data.source == "Good evening." }
        log("Transcript-only \(current?.data.sourceLang == current?.data.targetLang)")
        translating = true
        let original = engine.pid
        if let pid = original { kill(pid, SIGKILL) }
        await until { ready && engine.pid != original }
        log("Recovered \(engine.pid != original && ready)")
        type("おはようございます。", peer: true)
        await until { current?.data.source == "おはようございます。" }
        log("Post-crash \(current?.data.target ?? "")")
        sleep()
        log("Sleep \(!live && !ready && !osc)")
        wake()
        await until { ready }
        log("Wake \(ready && !live && !osc)")
        await wait(0.2)
        travel(0)
        desktop.send(["kind": "verifyControls"])
        await until { floating && !translating && prefs.peer == "ko" }
        desktop.send(["kind": "privateTest"])
        await until { current?.data.source == "Good morning!" }
        log("Private text \(current?.data.origin == "typed" && current?.data.channel == "self")")
        log("Shared controls \(floating && !translating && prefs.peer == "ko")")
        await wait(0.7)
        shutdown()
        NSApp.terminate(nil)
    }
}
