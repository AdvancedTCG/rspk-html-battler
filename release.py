#!/usr/bin/env python3
"""Makes the zip that anyone can play: one web page with the viewer, the cards, the decks, the duel engine and the AI in it.

    python3 release.py                     makes release/rspk-html-battler.zip. Card pictures come from the internet
    python3 release.py --pictures A.zip..  puts card pictures (NAME.webp, NAME.png) into the zip as well, for playing offline
    python3 release.py --version 1.0       the name of the version

Unzip it and open "Play.html". Nothing to install: Windows, Mac, Linux, and phones with a new browser.
engine/rspk/engine.wasm must fit data.xz: after engine/pack.py, run engine/web.py.
"""
import argparse, base64, glob, gzip, json, os, sys, time, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); arg = argparse.ArgumentParser(); arg.add_argument("--pictures", nargs="*", default=[]); arg.add_argument("--version", default=time.strftime("%Y-%m-%d")); arg = arg.parse_args()
sys.argv = sys.argv[:1]; sys.path.insert(0, HERE + "/engine")
import duels, viewer as V
R = HERE + "/engine/rspk/"

def tables(rom, page=4096):
    """The filled parts of the game's tables: place, length, contents"""
    out, at = b"", 0
    while at < len(rom):
        end = at
        while end < len(rom) and any(rom[end:end + page]): end += page
        if end > at: n = min(end, len(rom)) - at; out += at.to_bytes(4, "little") + n.to_bytes(4, "little") + rom[at:at + n]
        at = max(end, at + page)
    return out

def main():
    if not os.path.exists(R + "engine.wasm"): sys.exit("engine/rspk/engine.wasm is missing. Make it with engine/web.py")
    import hashlib; info = json.load(open(R + "info.json"))
    if info.get("wasm") != hashlib.sha1(open(R + "engine.wasm", "rb").read()).hexdigest(): sys.exit("engine.wasm is from another engine than data.xz. Run engine/web.py again")
    parts = [("wasm", open(R + "engine.wasm", "rb").read()), ("ram", open(R + "ram", "rb").read()), ("net", open(R + "true.net", "rb").read()), ("rom", tables(V.G.rom))]
    ais = [dict(id=x["id"], name=x["name"], brain=x["brain"], level=x.get("level", 1)) for x in V.brains() if x["id"] in ("true", "champion", "original", "easy")]
    pictures = {}
    for z in arg.pictures:
        for n in zipfile.ZipFile(z).namelist(): pictures.setdefault(n, z)
    kind = "webp" if any(n.endswith(".webp") for n in pictures) else "png" if pictures else ""
    data = dict(version=arg.version, engineId=V.ENGINE, cards=V.CARDS, decks=[dict(name=d["name"].title(), cards=d["cards"], kind=k) for d, k in zip(V.G.decks, V.KINDS)], ais=ais, facts=duels.FACTS, pics=kind, parts=[(n, len(b)) for n, b in parts],
                sizes=dict(brain=duels.SIZE, facts=V.FACTS, steps=V.STEPS, step=V.STEP, why=V.WHY, judge=duels.USE_JUDGE), engine=base64.b64encode(gzip.compress(b"".join(b for _, b in parts), 9, mtime=0)).decode())
    page = open(HERE + "/viewer.html", encoding="utf-8").read(); code = "<script>\nconst DATA=" + json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/") + ";\n" + open(HERE + "/web/local.js", encoding="utf-8").read() + "</script>\n"
    for f in ("peerjs.min.js", "online.js"):
        tag = '<script src="/%s"></script>' % f; assert page.count(tag) == 1; page = page.replace(tag, "<script>\n" + open(HERE + "/web/" + f, encoding="utf-8").read() + "</script>")
    at = page.index("<script>"); page = page[:at] + code + page[at:]
    os.makedirs(HERE + "/release", exist_ok=True); out = HERE + "/release/rspk-html-battler.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("RSPK HTML Battler/Play.html", page); z.write(HERE + "/web/Read me.txt", "RSPK HTML Battler/Read me.txt"); z.write(HERE + "/LICENSE", "RSPK HTML Battler/License.txt"); z.write(HERE + "/NOTICE.md", "RSPK HTML Battler/Notice.txt")
        known = V.KNOWN; n = 0
        for f, src in pictures.items():
            if f.rsplit(".", 1)[0] in known: n += 1; z.writestr(zipfile.ZipInfo("RSPK HTML Battler/cards/" + f), zipfile.ZipFile(src).read(f))
    print("%s: %.1f MB, %d cards, %d decks, %d pictures" % (out, os.path.getsize(out) / 1e6, len(V.CARDS), len(V.G.decks), n))

if __name__ == "__main__": main()
