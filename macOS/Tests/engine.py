import asyncio
import base64
import sys
import wave

from heart import Session, np


async def verify():
    s = Session()
    job = asyncio.create_task(s.consume())
    s.configure({"assist": True})
    for lang, c in [("ja", "peer"), ("en", "self")]:
        with wave.open(sys.argv[1] + "/" + lang + ".wav") as f:
            pcm = np.frombuffer(f.readframes(200000), dtype="<i2").astype("f") / 32768
        raw = np.pad(pcm, (2048, 8192)).tobytes()
        for i in range(0, len(raw), 4096):
            s.command(
                dict(
                    cmd="audio",
                    channel=c,
                    origin="fixture",
                    pcm=base64.b64encode(raw[i : i + 4096]),
                )
            )
        await s.queue.join()
        await asyncio.sleep(5)
    for t in ["一緒に遊びませんか？", "今日は駅の近くで面白い喫茶店を見つけたよ。"]:
        s.command(dict(cmd="text", channel="peer", text=t))
        await s.queue.join()
        await asyncio.sleep(6)
    assert s.latest >= 4
    job.cancel()
    await s.assist.close()


asyncio.run(verify())
