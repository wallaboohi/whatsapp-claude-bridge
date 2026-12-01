"""TCP forwarder for the Portwarp tunnel of the desktop (owner 1.12.2026).

The tunnel's local ports (set in the Portwarp client, cannot be edited without deleting the tunnel) are 14789 (main, public 10017) and 2007
(extra). Nothing listened there, which is the yellow triangle. This listens on both (127.0.0.1 only) and passes every connection to the
app server (127.0.0.1:8807), so the phone's app can reach the bridge from anywhere through the public address without Termux, ssh or Tailscale.
The app server itself still requires its Bearer token. Task: "YB app tunnel forward" (at logon).

    python tools/port_forward.py [spec ...]      default: 14789:8807 2007:8807
    spec = listen:target | bind:listen:target | bind:listen:target_host:target     (bind/target_host default to 127.0.0.1)
The laptop's backup tunnel uses the 4-part form: the laptop listens on its tunnel port and passes to the desktop's tailnet-only forwarder.
"""
import asyncio
import sys

DEFAULT = ["14789:8807", "2007:8807"]


async def pipe(r, w):
    try:
        while True:
            d = await r.read(65536)
            if not d:
                break
            w.write(d)
            await w.drain()
    except (ConnectionError, OSError, asyncio.CancelledError):
        pass
    finally:
        try:
            w.close()
        except OSError:
            pass


def handler(thost, target):
    async def h(cr, cw):
        try:
            tr, tw = await asyncio.wait_for(asyncio.open_connection(thost, target), 5)
        except (OSError, asyncio.TimeoutError):
            cw.close()
            return
        await asyncio.gather(pipe(cr, tw), pipe(tr, cw))
    return h


async def main(pairs):
    servers = []
    for p in pairs:
        parts = p.split(":")
        bind, thost = "127.0.0.1", "127.0.0.1"
        if len(parts) == 3:
            bind = parts[0]
        elif len(parts) == 4:
            bind, thost = parts[0], parts[2]
        lp, tp = int(parts[0] if len(parts) == 2 else parts[1]), int(parts[-1])
        servers.append(await asyncio.start_server(handler(thost, tp), bind, lp))
    await asyncio.gather(*(s.serve_forever() for s in servers))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or DEFAULT))
