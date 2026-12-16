import AVFoundation
import AppKit
import CoreAudio

struct HeartError: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
}

struct PlaybackSource: Identifiable, Equatable, Sendable {
    let id: AudioObjectID
    let pid: pid_t
    let path: String
    var name: String {
        if isVRChat { return "VRChat · Obelisk" }
        return URL(fileURLWithPath: path).lastPathComponent
    }
    var isVRChat: Bool { path.hasSuffix("/VRChat.app/Contents/MacOS/wsd") }

    static func property(_ id: AudioObjectID, _ key: AudioObjectPropertySelector) -> UInt32 {
        var a = AudioObjectPropertyAddress(
            mSelector: key, mScope: kAudioObjectPropertyScopeGlobal, mElement: 0)
        var size: UInt32 = 4
        var value: UInt32 = 0
        return AudioObjectGetPropertyData(id, &a, 0, nil, &size, &value) == noErr ? value : 0
    }

    static func active() -> [Self] {
        var a = AudioObjectPropertyAddress(
            mSelector: kAudioHardwarePropertyProcessObjectList,
            mScope: kAudioObjectPropertyScopeGlobal, mElement: 0)
        var size: UInt32 = 0
        guard AudioObjectGetPropertyDataSize(1, &a, 0, nil, &size) == noErr, size > 0 else { return [] }
        var ids = [UInt32](repeating: 0, count: Int(size) / 4)
        guard AudioObjectGetPropertyData(1, &a, 0, nil, &size, &ids) == noErr else { return [] }
        return ids.prefix(Int(size) / 4).compactMap { id in
            guard property(id, kAudioProcessPropertyIsRunningOutput) == 1 else { return nil }
            let pid = pid_t(property(id, kAudioProcessPropertyPID))
            var path = [CChar](repeating: 0, count: 4096)
            guard pid != getpid(), pid > 0, proc_pidpath(pid, &path, UInt32(path.count)) > 0 else {
                return nil
            }
            return Self(
                id: id, pid: pid, path: path.withUnsafeBufferPointer { String(cString: $0.baseAddress!) })
        }.sorted { $0.name < $1.name }
    }
}

final class PCMFeed: @unchecked Sendable {
    private let queue = DispatchQueue(label: "Heart.pcm", qos: .userInitiated)
    private let permits = DispatchSemaphore(value: 12)
    private var converter: AVAudioConverter?
    private let destination = AVAudioFormat(
        commonFormat: .pcmFormatFloat32, sampleRate: 16000, channels: 1, interleaved: false)!
    private let deliver: @Sendable (Data, Float) -> Void
    private var pending = Data()
    init(deliver: @escaping @Sendable (Data, Float) -> Void) { self.deliver = deliver }

    func accept(_ input: AVAudioPCMBuffer) {
        guard input.frameLength > 0, permits.wait(timeout: .now()) == .success else { return }
        guard let copy = AVAudioPCMBuffer(pcmFormat: input.format, frameCapacity: input.frameLength) else {
            permits.signal()
            return
        }
        copy.frameLength = input.frameLength
        let buffers = UnsafeMutableAudioBufferListPointer(copy.mutableAudioBufferList)
        let src = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: input.audioBufferList))
        for (dst, source) in zip(buffers, src) {
            if let to = dst.mData, let from = source.mData {
                memcpy(to, from, Int(min(dst.mDataByteSize, source.mDataByteSize)))
            }
        }
        nonisolated(unsafe) let owned = copy
        queue.async { [self] in
            defer { permits.signal() }
            convert(owned)
        }
    }

    private func convert(_ b: AVAudioPCMBuffer) {
        if converter?.inputFormat != b.format {
            converter = AVAudioConverter(from: b.format, to: destination)
            converter?.downmix = true
            converter?.primeMethod = .none
        }
        let size = AVAudioFrameCount(Double(b.frameLength) * 16000 / b.format.sampleRate + 128)
        guard let converter, let output = AVAudioPCMBuffer(pcmFormat: destination, frameCapacity: size) else {
            return
        }
        nonisolated(unsafe) var offset: AVAudioFrameCount = 0
        nonisolated(unsafe) let input = b
        let status = converter.convert(to: output, error: nil) { requested, flag in
            let left = input.frameLength - offset
            guard left > 0 else {
                flag.pointee = .noDataNow
                return nil
            }
            let length = min(requested, left)
            if length == input.frameLength {
                offset += length
                flag.pointee = .haveData
                return input
            }
            guard let part = AVAudioPCMBuffer(pcmFormat: input.format, frameCapacity: length) else {
                flag.pointee = .noDataNow
                return nil
            }
            part.frameLength = length
            let stride = Int(input.format.streamDescription.pointee.mBytesPerFrame)
            let out = UnsafeMutableAudioBufferListPointer(part.mutableAudioBufferList)
            let src = UnsafeMutableAudioBufferListPointer(
                UnsafeMutablePointer(mutating: input.audioBufferList))
            for (d, s) in zip(out, src) {
                if let dest = d.mData, let base = s.mData {
                    memcpy(dest, base.advanced(by: Int(offset) * stride), Int(length) * stride)
                }
            }
            offset += length
            flag.pointee = .haveData
            return part
        }
        guard status != .error, output.frameLength > 0, let channel = output.floatChannelData?[0] else {
            return
        }
        pending.append(Data(bytes: channel, count: Int(output.frameLength) * 4))
        if pending.count >= 4096 {
            let peak = pending.withUnsafeBytes { bytes in
                bytes.bindMemory(to: Float.self).reduce(Float.zero) { max($0, abs($1)) }
            }
            deliver(pending, peak)
            pending.removeAll(keepingCapacity: true)
        }
    }
}

@MainActor final class Inputs {
    private var engine: AVAudioEngine?
    private var tap: AudioObjectID = 0
    private var device: AudioObjectID = 0
    private var proc: AudioDeviceIOProcID?
    var micRunning: Bool { engine?.isRunning == true }
    var playbackRunning: Bool { proc != nil }

    func microphone(_ feed: PCMFeed) throws {
        stopMic()
        let e = AVAudioEngine()
        let node = e.inputNode
        let format = node.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else {
            throw HeartError("No microphone is available.")
        }
        node.installTap(onBus: 0, bufferSize: 1024, format: format, block: Self.micCallback(feed))
        engine = e
        do { try e.start() } catch {
            stopMic()
            throw error
        }
    }

    private nonisolated static func micCallback(_ feed: PCMFeed) -> AVAudioNodeTapBlock {
        { buffer, _ in feed.accept(buffer) }
    }

    func playback(_ source: PlaybackSource, _ feed: PCMFeed) throws {
        stopPlayback()
        let desc = CATapDescription(stereoMixdownOfProcesses: [source.id])
        desc.uuid = UUID()
        desc.name = "PuriPuly Heart"
        desc.isPrivate = true
        desc.muteBehavior = .unmuted
        func check(_ code: OSStatus) throws {
            guard code == noErr else {
                throw HeartError(
                    "Could not start application audio (\(code)). Check System Audio Recording in Privacy & Security."
                )
            }
        }
        do {
            try check(AudioHardwareCreateProcessTap(desc, &tap))
            var addr = AudioObjectPropertyAddress(
                mSelector: kAudioTapPropertyFormat, mScope: kAudioObjectPropertyScopeGlobal, mElement: 0)
            var stream = AudioStreamBasicDescription()
            var size = UInt32(MemoryLayout.size(ofValue: stream))
            try check(AudioObjectGetPropertyData(tap, &addr, 0, nil, &size, &stream))
            guard let format = AVAudioFormat(streamDescription: &stream) else {
                throw HeartError("Unsupported output format.")
            }
            let config: [String: Any] = [
                kAudioAggregateDeviceNameKey: "PuriPuly Heart",
                kAudioAggregateDeviceUIDKey: UUID().uuidString,
                kAudioAggregateDeviceIsPrivateKey: true,
                kAudioAggregateDeviceTapAutoStartKey: true,
                kAudioAggregateDeviceTapListKey: [
                    [
                        kAudioSubTapUIDKey: desc.uuid.uuidString,
                        kAudioSubTapDriftCompensationKey: true,
                    ]
                ],
            ]
            try check(AudioHardwareCreateAggregateDevice(config as CFDictionary, &device))
            try check(AudioDeviceCreateIOProcIDWithBlock(&proc, device, nil, Self.callback(format, feed)))
            try check(AudioDeviceStart(device, proc))
        } catch {
            stopPlayback()
            throw error
        }
    }

    private nonisolated static func callback(_ format: AVAudioFormat, _ feed: PCMFeed) -> AudioDeviceIOBlock {
        { _, data, _, _, _ in
            if let pcm = AVAudioPCMBuffer(pcmFormat: format, bufferListNoCopy: data, deallocator: nil) {
                feed.accept(pcm)
            }
        }
    }

    func stopPlayback() {
        if let proc {
            AudioDeviceStop(device, proc)
            AudioDeviceDestroyIOProcID(device, proc)
        }
        if device != 0 { AudioHardwareDestroyAggregateDevice(device) }
        if tap != 0 { AudioHardwareDestroyProcessTap(tap) }
        device = 0
        proc = nil
        tap = 0
    }

    func stopMic() {
        if let engine {
            engine.inputNode.removeTap(onBus: 0)
            engine.stop()
        }
        engine = nil
    }

    func stop() {
        stopMic()
        stopPlayback()
    }
}
