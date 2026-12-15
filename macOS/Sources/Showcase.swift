import AppKit

extension Studio {
    func showcase() async {
        guard let path = ProcessInfo.processInfo.environment["PURI_QA_DIR"], preview else { return }
        let dir = URL(fileURLWithPath:path)
        func log(_ text:String) { FileHandle.standardOutput.write(Data((text+"\n").utf8)) }
        func wait(_ seconds:Double) async {
            try? await Task.sleep(for:.milliseconds(Int(seconds*1000)))
        }
        func until(_ condition:()->Bool) async {
            for _ in 0..<400 {
                if condition() { return }
                await wait(0.1)
            }
            log("Timeout \(stage) \(issue)")
        }
        func capture(_ name:String, _ window:NSWindow?) async {
            await wait(0.7)
            guard let view = window?.contentView, let bitmap = view.bitmapImageRepForCachingDisplay(in:view.bounds) else {
                log("Missing window \(name)")
                return
            }
            view.cacheDisplay(in:view.bounds,to:bitmap)
            try? bitmap.representation(using:.png,properties:[:])?.write(to:dir.appending(path:name+".png"))
            log("Saved \(name) \(bitmap.pixelsWide)x\(bitmap.pixelsHigh)")
        }
        await until { ready }
        guard ready else { NSApp.terminate(nil); return }
        let window = NSApp.windows.first { $0.title == "PuriPuly Heart" } ?? NSApp.mainWindow
        window?.setContentSize(NSSize(width:1090,height:746))
        await capture("Welcome",window)
        finishWelcome()
        for lang in ["ja","en"] {
            let count = history.count
            fixture(lang)
            await until { history.count > count && !sample }
            log("Fixture \(lang) \(current?.data.source ?? "-") -> \(current?.data.target ?? "-")")
        }
        type("一緒に遊びませんか？",peer:true)
        await until { !options.isEmpty && history.count >= 3 }
        await wait(1)
        log("Replies \(options.count)")
        await capture("Dashboard",window)
        page = 1
        await capture("Conversation",window)
        prefs.theme = "Dark"
        await capture("Dark",window)
        page = 0
        await capture("Dashboard Dark",window)
        showPanel()
        await capture("Floating",NSApp.windows.first { $0 is NSPanel && $0.isVisible && $0.level == .floating })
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
        page = 1
        showSettings = true
        await wait(1)
        await capture("Settings",window?.attachedSheet)
        showSettings = false
        prefs.peer = "zh"
        type("你好，欢迎来到这个世界！",peer:true)
        await until { current?.data.sourceLang == "zh" }
        log("Mandarin \(current?.data.first?.map(\.reading) ?? [])")
        prefs.peer = "ko"
        type("안녕하세요. 반갑습니다.",peer:true)
        await until { current?.data.sourceLang == "ko" }
        log("Korean \(current?.data.first?.map(\.reading) ?? [])")
        prefs.peer = "ja"
        type(String(repeating:"今日はいい天気ですね。東京の駅で会いましょう。",count:6),peer:true)
        await until { (current?.data.source?.count ?? 0)>120 }
        await capture("Long",window)
        expanded = false
        showAssist = false
        await capture("Collapsed",window)
        translating = false
        type("Good evening.",peer:false)
        await until { current?.data.source == "Good evening." }
        log("Transcript-only \(current?.data.sourceLang == current?.data.targetLang)")
        translating = true
        let original = engine.pid
        if let pid = original { kill(pid,SIGKILL) }
        await until { ready && engine.pid != original }
        log("Recovered \(engine.pid != original && ready)")
        type("おはようございます。",peer:true)
        await until { current?.data.source == "おはようございます。" }
        log("Post-crash \(current?.data.target ?? "")")
        sleep()
        log("Sleep \(!live && !ready && !osc)")
        wake()
        await until { ready }
        log("Wake \(ready && !live && !osc)")
        shutdown()
        NSApp.terminate(nil)
    }
}
