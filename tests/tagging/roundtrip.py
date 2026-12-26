"""Run after cargo build with Mutagen installed. Uses silent frames in a temporary library."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from mutagen.id3 import ID3, APIC, USLT, TXXX, TPE1, TALB

audio = (bytes.fromhex("fffb9000") + bytes(413)) * 100
picture = bytes.fromhex("89504e470d0a1a0a") + bytes(32)

class Source(BaseHTTPRequestHandler):
    def do_GET(self):
        item = dict(trackName="歌名", artistName="0歌手", collectionName="候选专辑",
                    trackTimeMillis=2612, trackId=1, plainLyrics="模拟歌词")
        if self.path.startswith("/search"):
            term = parse_qs(urlparse(self.path).query)["term"][0]
            self.server.terms.append(term)
            item = {"results":[item]}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(item).encode())

def api(route, body=None, method=None):
    req = urllib.request.Request("http://127.0.0.1:19872/api/" + route,
        None if body is None else json.dumps(body).encode(),
        {"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=5) as res:
        return json.load(res)

def seed(path, version):
    tag = ID3()
    tag.add(TALB(encoding=3, text="外部专辑"))
    tag.add(TPE1(encoding=3, text=["甲","乙"]))
    tag.add(TXXX(encoding=3, desc="custom", text="测试"))
    tag.add(APIC(encoding=3, mime="image/png", type=3, data=picture))
    tag.add(USLT(encoding=3, lang="eng", desc="test", text="测试歌词"))
    tag.save(path, v2_version=version, v23_sep=None)

def test():
    api("scan", {})
    for _ in range(100):
        tracks = api("tracks")["items"]
        if len(tracks) == 4:
            break
        time.sleep(.05)
    assert len(tracks) == 4
    for t in tracks:
        path = Path(t["path"])
        key = str(t["id"])
        if path.stem == "001":
            assert not t["search_title"]
            assert not api("scrape/auto", {"ids":[t["id"]]})["results"][0]["ok"]
            assert path.read_bytes() == audio
            continue
        assert t["search_title"] == "歌名"
        if path.stem.startswith("0"):
            assert t["search_artist"] == "0歌手"
            preview = api("scrape/auto", {"ids":[t["id"]],"overwrite":True})
            assert preview["results"][0]["preview"], preview
            assert server.terms[-1] == "0歌手 歌名"
            assert path.read_bytes() == audio
        else:
            seed(path,int(path.stem[0]))
        for i in range(2):
            patch = {"title":"中文"+str(i)}
            if i == 0:
                patch.update(date="2024-06-07", track="3", track_total="12", artists=["甲","乙"])
            api("tracks/"+key, patch, "PATCH")
            raw = path.read_bytes()
            assert raw[:5] == b"ID3\x04\x00"
            assert raw[10+sum(n << (7*(3-j)) for j,n in enumerate(raw[6:10])):] == audio
            tag = ID3(path)
            print(path.name, i, "ID3", tag.version)
            assert str(tag["TIT2"]) == patch["title"]
            assert str(tag["TDRC"]) == "2024-06-07"
            assert str(tag["TRCK"]) == "3/12"
            assert tag["TXXX:ARTISTS"].text == ["甲","乙"]
            if not path.stem.startswith("0"):
                assert str(tag["TALB"]) == "外部专辑"
                assert tag["TPE1"].text == ["甲","乙"]
                assert tag["APIC:"].data == picture
                assert tag["USLT:test:eng"].text == "测试歌词"
                assert str(tag["TXXX:custom"]) == "测试"
        before = path.read_bytes()
        preview = api("scrape/auto", {"ids":[t["id"]],"threshold":0,"overwrite":True})
        assert "title" in preview["results"][0]["fields"]
        assert path.read_bytes() == before
        api("scrape/apply", {"track_id":t["id"],"candidate":{"title":"禁止覆盖"},"fields":[],"overwrite":True})
        assert path.read_bytes() == before
        result = api("scrape/auto", {"ids":[t["id"]],"threshold":0})
        assert result["results"][0]["ok"], result
        assert str(ID3(path)["TIT2"]) == "中文1"
        if path.stem.startswith("0"):
            assert str(ID3(path)["TALB"]) == "候选专辑"
        else:
            assert str(ID3(path)["TALB"]) == "外部专辑"
            assert ID3(path)["APIC:"].data == picture
            assert ID3(path)["USLT:test:eng"].text == "测试歌词"
        api("scrape/apply", {"track_id":t["id"],"candidate":{"title":"禁止覆盖","artist":"新歌手"},"fields":["artist"],"overwrite":True})
        assert str(ID3(path)["TIT2"]) == "中文1"
        assert str(ID3(path)["TPE1"]) == "新歌手"

        if not path.stem.startswith("0"):
            tag = ID3(path)
            tag.add(TALB(encoding=3, text="外部二次编辑"))
            tag.save(path)
            api("lyrics/apply", dict(track_id=t["id"], source="lrclib", source_id="1",
                overwrite=True, embed=True, write_file=False))
            tag = ID3(path)
            assert str(tag["TALB"]) == "外部二次编辑"
            assert tag["APIC:"].data == picture
            assert tag["TXXX:ARTISTS"].text == ["甲","乙"]
            assert str(tag["TXXX:custom"]) == "测试"
            assert "模拟歌词" in tag.getall("USLT")[0].text
            assert not path.with_suffix(".lrc").exists()
            assert path.read_bytes().endswith(audio)

with tempfile.TemporaryDirectory() as root, HTTPServer(("127.0.0.1",0), Source) as server:
    server.terms = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    sources = [dict(id=name, adapter=name, enabled=True, base_url=f"http://127.0.0.1:{server.server_port}")
               for name in ("itunes","lrclib")]
    (Path(root)/"config.json").write_text(json.dumps(dict(sources=sources, sources_initialized=True, sources_version=3)))
    music = Path(root)/"music"
    music.mkdir()
    for name in ["001","0歌手 - 歌名","3歌手 - 歌名","4歌手 - 歌名"]:
        (music/(name+".mp3")).write_bytes(audio)
    proc = subprocess.Popen(["target/debug/tagnest","--data",root,"--music",str(music),"--bind","127.0.0.1","--port","19872"])
    try:
        time.sleep(.5)
        assert proc.poll() is None
        test()
    finally:
        proc.terminate()
        proc.wait()
        server.shutdown()
