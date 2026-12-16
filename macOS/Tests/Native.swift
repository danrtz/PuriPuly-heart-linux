import AVFoundation
import Foundation
import Synchronization

@main struct NativeChecks {
    static func main() throws {
        let good = Event(
            kind: "caption", channel: "self", target: "おはよう", sourceLang: "en", targetLang: "ja",
            origin: "live", token: "this session")
        precondition(Chatbox.message(good, enabled: true, token: "this session") == "おはよう")
        precondition(Chatbox.message(good, enabled: false, token: "this session") == nil)
        precondition(Chatbox.message(good, enabled: true, token: "expired") == nil)
        var incomplete = good
        incomplete.sourceLang = nil
        precondition(Chatbox.message(incomplete, enabled: true, token: "this session") == nil)
        incomplete.sourceLang = "ja"
        precondition(Chatbox.message(incomplete, enabled: true, token: "this session") == nil)
        for kind in ["caption", "replies", "explanation"] {
            for channel in ["self", "peer"] {
                for source in ["typed", "fixture", "live"] {
                    var value = good
                    value.kind = kind
                    value.channel = channel
                    value.origin = source
                    if kind != "caption" || channel != "self" || source != "live" {
                        precondition(Chatbox.message(value, enabled: true, token: "this session") == nil)
                    }
                }
            }
        }
        let long = String(repeating: "かな🇯🇵가족👩🏾‍💻 ", count: 55)
        let pages = Chatbox.pages(long)
        precondition(pages.joined() == long && pages.allSatisfy { $0.utf16.count <= 144 })
        let packet = Chatbox.packet("test")
        precondition(
            packet.count == 32 && packet.starts(with: Data("/chatbox/input\0\0,sTF\0\0\0\0test".utf8)))
        print("OSC policy, UTF-16 paging and OSC padding passed")
        if CommandLine.arguments.count == 2, let port = UInt16(CommandLine.arguments[1]), port > 49151 {
            try Chatbox.send("PuriPuly test", port: port)
            print("Test datagram submitted to isolated port \(port)")
        }
        let count = Mutex(0)
        let check = DispatchSemaphore(value: 0)
        let pcm = PCMFeed { data, peak in
            precondition(peak > 0.05 && peak < 1.1)
            count.withLock { $0 += data.count / 4 }
            check.signal()
        }
        for rate in [48000.0, 44100, 16000] {
            let format = AVAudioFormat(standardFormatWithSampleRate: rate, channels: rate == 16000 ? 1 : 2)!
            let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(rate / 5))!
            buffer.frameLength = buffer.frameCapacity
            for ch in 0..<Int(format.channelCount) {
                for i in 0..<Int(buffer.frameLength) {
                    buffer.floatChannelData![ch][i] = Float(0.2 * sin(2 * Double.pi * 400 * Double(i) / rate))
                }
            }
            for _ in 0..<5 {
                pcm.accept(buffer)
                precondition(check.wait(timeout: .now() + 4) == .success)
            }
        }
        let total = count.withLock { $0 }
        guard (47600...48400).contains(total) else {
            print("Conversion failed", total)
            exit(2)
        }
        print("48 kHz stereo → 44.1 kHz stereo → 16 kHz mono switching passed, \(total) samples")
        print("Playback sources discovered without starting a tap", PlaybackSource.active().count)
    }
}
