import asyncio
import json
import os
import re
import subprocess
import sys
import threading
import time
import wave

from heart import Session, np

from puripuly_heart.core.overlay.conversation_assist import _prompt

lines = [
    ("ja", "en", "このワールドの音楽が好きです。"),
    ("en", "ja", "Would you like to visit the city together?"),
    ("ja", "en", "今日は仕事が忙しかったんだ。"),
    ("en", "ja", "My microphone was muted. Can you hear me now?"),
    ("ja", "en", "ちょっと待ってください。"),
    ("en", "ja", "Thanks for showing me around."),
    ("ja", "en", "週末に何か予定はある？"),
    ("en", "ja", "The view from here is amazing."),
]


def monitor(stop):
    while not stop.is_set():

        def read(*args):
            return subprocess.check_output(args, text=True)

        ps = read("ps", "-axo", "pid,%cpu,rss,comm")
        mine = next(x.split()[:3] for x in ps.splitlines() if x.split()[0] == str(os.getpid()))
        game = [
            x.split()[:3]
            for x in ps.splitlines()
            if x.endswith(("virgl_render_server", "fexdarwin-run", "/wsd"))
        ]
        gpu = re.search(
            r'"Device Utilization %"\s*=\s*(\d+)', read("ioreg", "-r", "-c", "IOAccelerator", "-l")
        )
        memory = read("memory_pressure", "-Q").strip().split()[-1]
        print(
            json.dumps(
                dict(
                    kind="resource",
                    t=time.time(),
                    gpu=int(gpu[1]) if gpu else None,
                    free=memory,
                    pressure=read("sysctl", "-n", "kern.memorystatus_vm_pressure_level").strip(),
                    swap=read("sysctl", "-n", "vm.swapusage").strip(),
                    cpu=float(mine[1]),
                    rss=int(mine[2]),
                    gameCPU=sum(float(x[1]) for x in game),
                    gameTasks=len(game),
                )
            )
        )
        stop.wait(0.95)


async def main():
    import mlx.core as mx

    stop = threading.Event()
    m = threading.Thread(target=monitor, args=(stop,), daemon=True)
    m.start()
    s = Session()
    await asyncio.sleep(3)
    for lang in ("ja", "en", "ja", "en"):
        with wave.open(sys.argv[1] + "/" + lang + ".wav") as f:
            pcm = np.frombuffer(f.readframes(200000), dtype="<i2").astype("f") / 32768
        t = time.monotonic()
        r = await s.gpu.run(s.gpu.recognize, pcm, lang)
        print(
            json.dumps(
                dict(kind="speech", duration=time.monotonic() - t, text=r), ensure_ascii=False
            )
        )
    print("warm", await s.translate(*lines[0], False))

    async def background():
        async for _ in s.model._lines(
            _prompt(s.model.preferences, "ja", "en"),
            {"last_peer": ["peer", "この公園の桜は本当にきれいだね。"]},
            90,
            cards=True,
        ):
            pass

    for i, turn in enumerate(lines):
        for active in [True, False] if i % 2 else [False, True]:
            s.configure({"assist": active})
            if active:
                task = asyncio.create_task(background())
            await asyncio.sleep(0.4)
            pre = s.gpu.preempted
            t = time.monotonic()
            s.gpu.interrupt()
            response = await s.translate(*turn, False)
            ms = round((time.monotonic() - t) * 1000)
            if active:
                await task
            print(
                json.dumps(
                    dict(
                        kind="result",
                        t=time.time(),
                        id=i,
                        active=active,
                        ms=ms,
                        interrupted=s.gpu.preempted - pre,
                        response=response,
                        peak=mx.get_peak_memory(),
                    ),
                    ensure_ascii=False,
                )
            )
    stop.set()
    await s.assist.close()


asyncio.run(main())
