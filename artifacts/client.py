import json, sys, time, threading, subprocess, os, urllib.request

BASE = "http://127.0.0.1:8998"

def gpu_mem():
    try:
        out = subprocess.check_output(
            ["nvidia-smi","--query-gpu=memory.used,temperature.gpu,power.draw,utilization.gpu","--format=csv,noheader,nounits"],
            text=True, timeout=5).strip()
        p = [x.strip() for x in out.split(",")]
        return float(p[0]), float(p[1]), float(p[2]), float(p[3])
    except Exception:
        return None

def proc_mem():
    try:
        out = subprocess.check_output(
            ["powershell","-NoProfile","-Command",
             "$p=Get-Process rustingstrata -ErrorAction SilentlyContinue; if($p){[math]::Round(($p|Measure-Object WorkingSet64 -Sum).Sum/1GB,2)}else{0}"],
            text=True, timeout=15).strip()
        return float(out)
    except Exception:
        return None

def sys_ram():
    try:
        out = subprocess.check_output(
            ["powershell","-NoProfile","-Command",
             "$o=Get-CimInstance Win32_OperatingSystem; [math]::Round(($o.TotalVisibleMemorySize-$o.FreePhysicalMemory)/1MB,2)"],
            text=True, timeout=15).strip()
        return float(out)
    except Exception:
        return None

def main():
    prompt_file, max_tokens, out_file = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    extra = json.loads(sys.argv[4]) if len(sys.argv) > 4 else {}
    prompt = open(prompt_file, encoding="utf-8").read()
    body = {
        "model": "qwen4-35b-a3b",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.0,
        "seed": 42,
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    body.update(extra)
    req = urllib.request.Request(BASE + "/v1/chat/completions",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    peak_vram = 0.0; peak_proc = 0.0; peak_ram = 0.0; peak_temp = 0.0; peak_w = 0.0; peak_util = 0.0
    stop = threading.Event()
    def sampler():
        nonlocal peak_vram, peak_proc, peak_ram, peak_temp, peak_w, peak_util
        while not stop.is_set():
            g = gpu_mem()
            if g:
                peak_vram = max(peak_vram, g[0]); peak_temp = max(peak_temp, g[1])
                peak_w = max(peak_w, g[2]); peak_util = max(peak_util, g[3])
            pm = proc_mem()
            if pm: peak_proc = max(peak_proc, pm)
            sr = sys_ram()
            if sr: peak_ram = max(peak_ram, sr)
            time.sleep(0.4)
    t = threading.Thread(target=sampler, daemon=True); t.start()

    start = time.time(); ttft = None; chunks = []; usage = None; finish = None
    with urllib.request.urlopen(req, timeout=3600) as resp:
        for raw in resp:
            line = raw.decode("utf-8").strip()
            if not line.startswith("data:"): continue
            data = line[5:].strip()
            if data == "[DONE]": break
            try: obj = json.loads(data)
            except Exception: continue
            if obj.get("usage"): usage = obj["usage"]
            for ch in obj.get("choices", []):
                if ch.get("finish_reason"): finish = ch["finish_reason"]
                piece = (ch.get("delta") or {}).get("content") or ""
                if piece:
                    if ttft is None: ttft = time.time() - start
                    chunks.append(piece)
    total = time.time() - start
    stop.set(); t.join(timeout=3)
    text = "".join(chunks)
    open(out_file, "w", encoding="utf-8").write(text)
    u = usage or {}
    pt = u.get("prompt_tokens"); ct = u.get("completion_tokens")
    gen_time = total - (ttft or 0)
    res = {
        "file": os.path.basename(prompt_file), "max_tokens": max_tokens,
        "prompt_tokens": pt, "completion_tokens": ct,
        "ttft_s": round(ttft or 0, 3), "total_s": round(total, 2),
        "prefill_tps": round(pt / ttft, 1) if ttft else None,
        "decode_tps": round((ct - 1) / gen_time, 2) if ct and gen_time > 0 else None,
        "vram_peak_mb": peak_vram, "proc_ws_peak_gb": peak_proc, "sys_ram_used_peak_gb": peak_ram,
        "gpu_temp_peak_c": peak_temp, "gpu_power_peak_w": peak_w, "gpu_util_peak": peak_util,
        "chars": len(text), "finish_reason": finish,
    }
    print(json.dumps(res, ensure_ascii=False))

main()
