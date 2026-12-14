import json, sys, time, base64, urllib.request
BASE = "http://127.0.0.1:8998"
img = open(r"C:\Users\Admin\AppData\Local\Temp\opencode\bench\invoice.png","rb").read()
b64 = base64.b64encode(img).decode()
q = ("Đọc hóa đơn trong ảnh và trả về JSON gồm: invoice_id, customer, date, currency, các dòng hàng "
     "(sku, qty, unit_price, line_total), subtotal, tax, total, status, ref. Sau đó trả lời: tổng tiền "
     "trong ảnh có khớp với phép tính của các dòng hàng không? Nếu lệch, chỉ rõ lệch bao nhiêu. "
     "Cuối cùng, chép lại nguyên văn dòng code xuất hiện trong ảnh.")
body = {"model":"qwen4-35b-a3b","messages":[{"role":"user","content":[
    {"type":"text","text":q},
    {"type":"image_url","image_url":{"url":"data:image/png;base64,"+b64}}]}],
    "temperature":0.0,"seed":42,"max_tokens":1200,"stream":True}
req = urllib.request.Request(BASE+"/v1/chat/completions", data=json.dumps(body).encode(),
    headers={"Content-Type":"application/json"})
start=time.time(); ttft=None; chunks=[]; usage=None
with urllib.request.urlopen(req, timeout=1800) as resp:
    for raw in resp:
        line=raw.decode("utf-8").strip()
        if not line.startswith("data:"): continue
        d=line[5:].strip()
        if d=="[DONE]": break
        try: o=json.loads(d)
        except Exception: continue
        if o.get("usage"): usage=o["usage"]
        for ch in o.get("choices",[]):
            p=(ch.get("delta") or {}).get("content") or ""
            if p:
                if ttft is None: ttft=time.time()-start
                chunks.append(p)
text="".join(chunks)
open(r"C:\Users\Admin\AppData\Local\Temp\opencode\bench\out_vision.md","w",encoding="utf-8").write(text)
print(json.dumps({"prompt_tokens":(usage or {}).get("prompt_tokens"),
                  "completion_tokens":(usage or {}).get("completion_tokens"),
                  "ttft_s":round(ttft or 0,2),"total_s":round(time.time()-start,2),
                  "chars":len(text)}, ensure_ascii=False))
