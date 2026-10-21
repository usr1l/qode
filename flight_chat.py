#!/usr/bin/env python3
"""Offline browser chat for an existing LM Studio server. Python standard library only."""
import base64
import hashlib
import json
import mimetypes
import os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

HOST, PORT = "127.0.0.1", 8765
UPSTREAM = "http://127.0.0.1:1234/api/v1/chat"
SCREENSHOTS = Path("/mnt/c/Users/zheng/OneDrive/Pictures/Screenshots 1")
MAX_BODY = 12 * 1024 * 1024
FILES = {}
EXTENSIONS = {".png", ".jpg", ".jpeg"}

PAGE = r'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="dark"><title>Local Qwen chat</title>
<style>
:root{color-scheme:dark;--bg:#101317;--panel:#181d23;--field:#12171c;--line:#303740;--text:#e7ecf1;--muted:#a3adb8;--accent:#a7ddcc}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.6 "Segoe UI",system-ui,sans-serif}
.workspace{width:min(100%,900px);margin:0 auto;padding:32px 28px}
.header{display:flex;justify-content:space-between;align-items:center;gap:20px;padding-bottom:24px;border-bottom:1px solid var(--line)}
h1{font-size:24px;font-weight:650;letter-spacing:-.6px;line-height:1.25;margin:0 0 7px}
.subtitle{font-size:13px;color:var(--muted);margin:0}
.actions{display:flex;gap:8px;flex-wrap:wrap}
button,input,textarea,select{font:inherit;color:inherit}
button{min-height:38px;padding:8px 13px;line-height:1.3;border:1px solid var(--line);border-radius:9px;background:#222931;font-size:13px;font-weight:550;cursor:pointer;transition:background .15s,border-color .15s}
button:hover:not(:disabled){background:#2c3540;border-color:#56616e}
button:disabled{opacity:.45;cursor:not-allowed}
button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.secondary{background:transparent;color:var(--muted)}
.conversation{padding:20px 0}
.empty-state{padding:38px 20px;text-align:center}
.empty-state h2{font-size:21px;line-height:1.4;letter-spacing:-.4px;font-weight:500;margin:0 0 8px}
.empty-state p{font-size:14px;color:var(--muted);margin:0}
.conversation:has(#chat:not(:empty)) .empty-state{display:none}
#chat{max-height:52vh;overflow:auto;scrollbar-color:#45505c transparent;scrollbar-gutter:stable;overflow-wrap:anywhere}
#chat:empty{display:none}
.message{padding:18px 20px;border:1px solid var(--line);border-radius:12px;margin:0 0 12px;background:var(--panel);line-height:1.7;white-space:pre-wrap}
.message.user{background:#14191e;margin-left:32px}
.role{font-size:12px;font-weight:650;color:var(--accent);margin-bottom:6px;white-space:normal}
.message.user .role{color:var(--muted)}
.message-content{white-space:pre-wrap}
img{max-width:100%;max-height:300px;display:block;object-fit:contain;border-radius:8px;margin:12px 0}
.composer{border:1px solid #414b57;background:var(--panel);border-radius:16px;padding:18px 20px 16px;box-shadow:0 8px 28px #00000018}
.composer:focus-within{border-color:#739d91}
.field-heading{display:flex;justify-content:space-between;align-items:center;gap:12px;font-size:13px;font-weight:600}
.shortcut{font-size:12px;font-weight:400;color:var(--muted)}
textarea{display:block;resize:vertical;box-sizing:border-box;width:100%;min-width:0;line-height:1.6}
#prompt{min-height:112px;padding:12px 0;border:0;background:transparent;border-radius:0;outline:none}
#prompt::placeholder{color:#919ca8}
.composer-footer{display:flex;align-items:center;justify-content:space-between;gap:14px;padding-top:12px;border-top:1px solid var(--line)}
.file-control{display:flex;align-items:center;gap:10px;min-width:0;flex:1}
.file-control input{min-width:0;width:min(100%,310px);font-size:12px;color:var(--muted);border-radius:7px}
input::file-selector-button{font:550 13px "Segoe UI",system-ui,sans-serif;color:var(--text);background:#252e37;border:1px solid #414b57;border-radius:7px;padding:9px 12px;margin-right:10px;cursor:pointer}
input::file-selector-button:hover{background:#323e4a}
#send{background:var(--accent);color:#102b22;border-color:var(--accent);min-width:92px;font-weight:650}
#send:hover:not(:disabled){background:#bce9dc;border-color:#bce9dc}
.attachment-preview{display:flex;flex-wrap:wrap;align-items:center;gap:14px;padding:12px 0}
.attachment-preview:has(#preview[hidden]){display:none}
#preview{max-width:180px;max-height:140px;margin:0;border:1px solid var(--line)}
#remove{background:transparent;color:var(--muted)}
#status{margin:12px 0 0;padding:10px 13px;border-radius:9px;background:#1d2630;color:#c6d5e4;font-size:13px;white-space:pre-wrap;overflow-wrap:anywhere}
#status:empty{display:none}
.support{margin-top:20px;border-top:1px solid var(--line)}
details{font-size:13px;color:var(--muted)}
.support>details{border-bottom:1px solid var(--line)}
summary{cursor:pointer;padding:14px 2px;color:#bdc6d0;font-weight:500}
summary::marker{color:#8592a0;font-size:11px}
summary:hover{color:var(--text)}
.details-body{padding:0 2px 16px}
.details-body>label{display:block;margin:0 0 8px;color:var(--text)}
.note{font-size:12px;line-height:1.65;color:var(--muted);margin:12px 0 0;overflow-wrap:anywhere}
.screenshot-controls{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:8px;align-items:center}
select{width:100%;min-width:0;max-width:100%;height:38px;padding:7px 10px;border:1px solid #414b57;border-radius:8px;background:var(--field);font-size:13px;text-overflow:ellipsis}
#system{min-height:90px;padding:10px 12px;border:1px solid #414b57;border-radius:8px;background:var(--field);font-size:13px}
#system:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.footer{padding-top:16px;font-size:12px;color:var(--muted);text-align:center}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
@media(max-width:600px){
.workspace{padding:22px 16px}
.header{align-items:flex-start;gap:16px;flex-direction:column;padding-bottom:18px}
h1{font-size:22px}.actions{width:100%}
.conversation{padding:14px 0}.empty-state{padding:24px 8px}.empty-state h2{font-size:19px}
.composer{padding:15px 14px}.composer-footer{align-items:flex-end;gap:10px}
.file-control input{width:100%}input::file-selector-button{display:block;margin:0 0 5px}
.screenshot-controls{grid-template-columns:minmax(0,1fr) auto}
.screenshot-controls #refresh{grid-column:1/-1;justify-self:start}
.message.user{margin-left:12px}.message{padding:14px}.shortcut{font-size:11px}
}
@media(prefers-reduced-motion:reduce){button{transition:none}}
</style></head><body>
<main class="workspace">
<header class="header">
<div><h1>Local Qwen chat</h1><p class="subtitle">Qwen 3.5 9B &middot; 64K context &middot; CPU</p></div>
<div class="actions"><button id="clear" class="secondary">Clear chat</button><button id="export" class="secondary">Export chat</button></div>
</header>
<section class="conversation" aria-label="Conversation">
<div class="empty-state"><h2>What would you like to work on?</h2><p>Ask a question, work through some code, or explore an image.</p></div>
<div id="chat" aria-live="polite"></div>
</section>
<section class="composer" aria-label="Write a message">
<div class="field-heading"><label for="prompt">Message</label><span class="shortcut">Ctrl+Enter to send</span></div>
<textarea id="prompt" placeholder="Ask anything, or paste a screenshot with Ctrl+V."></textarea>
<div class="attachment-preview"><img id="preview" alt="Selected image preview" hidden><button id="remove">Remove image</button></div>
<div class="composer-footer">
<div class="file-control"><label for="file" class="sr-only">Attach image</label><input id="file" type="file" accept="image/png,image/jpeg,image/webp"></div>
<button id="send">Send</button>
</div>
</section>
<div id="status" role="status"></div>
<div class="support">
<details><summary>Choose from your screenshots</summary><div class="details-body">
<div class="screenshot-controls"><button id="refresh">List screenshots</button><select id="screenshots" aria-label="Screenshot file"><option value="">Select a screenshot</option></select><button id="attach">Attach image</button></div>
<p class="note">Windows folder: OneDrive / Pictures / Screenshots 1. Only the image you select is opened. You can also choose a file above or paste an image into your message. Images are resized locally to at most 1280 pixels per side.</p>
</div></details>
<details><summary>Instructions and context</summary><div class="details-body">
<label for="system">Instructions sent with every message</label><textarea id="system">Answer clearly and concisely. If uncertain, say so. When an image is attached, describe only what you can actually see.</textarea>
<p class="note">The latest six messages are sent with each request. Attach an image again when asking another question about it. Long text or large images can still exceed the 65,536-token context limit. Replies allow up to 1,024 tokens.</p>
<p class="note">Thinking is disabled for faster replies. Chatting does not train the model. Keep the local service running. Export your chat before closing or reloading this page.</p>
</div></details>
</div>
<footer class="footer">Runs on your device. Works offline. CPU responses may take a few minutes.</footer>
</main>
<script>
const $=id=>document.getElementById(id);let history=[],attachment=null,busy=false;
function status(s){$('status').textContent=s}
function setBusy(b){busy=b;['send','clear','attach','refresh','remove','file','screenshots','prompt','system'].forEach(id=>$(id).disabled=b)}
function render(){const box=$('chat');box.replaceChildren();for(const m of history){const div=document.createElement('div');div.className='message '+m.role;const role=document.createElement('div');role.className='role';role.textContent=m.role==='user'?'You':'Qwen';div.append(role);if(m.image){const im=document.createElement('img');im.src=m.image;im.alt='Submitted image';div.append(im)}const t=document.createElement('div');t.className='message-content';t.textContent=m.text;div.append(t);if(m.reasoning){const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('div');s.textContent='Model reasoning output';p.textContent=m.reasoning;d.append(s,p);div.append(d)}box.append(div)}box.scrollTop=box.scrollHeight}
async function imageFrom(file){if(busy)return;if(!file.type.startsWith('image/'))throw Error('Choose an image file.');if(file.size>40*1024*1024)throw Error('Image is larger than 40 MB. Choose a smaller image.');const url=URL.createObjectURL(file);try{const im=new Image();im.src=url;await im.decode();const scale=Math.min(1,1280/Math.max(im.width,im.height));const c=document.createElement('canvas');c.width=Math.max(1,Math.round(im.width*scale));c.height=Math.max(1,Math.round(im.height*scale));const ctx=c.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,c.width,c.height);ctx.drawImage(im,0,0,c.width,c.height);attachment=c.toDataURL('image/jpeg',.88);$('preview').src=attachment;$('preview').hidden=false;status('Image attached. Add a question and press Send.')}finally{URL.revokeObjectURL(url)}}
$('file').onchange=async e=>{try{if(e.target.files[0])await imageFrom(e.target.files[0])}catch(e){status(e.message)}};
$('prompt').addEventListener('paste',async e=>{const item=Array.from(e.clipboardData.items).find(i=>i.type.startsWith('image/'));if(item){e.preventDefault();try{await imageFrom(item.getAsFile())}catch(err){status(err.message)}}});
function removeImage(){attachment=null;$('preview').hidden=true;$('preview').removeAttribute('src');$('file').value=''}
$('remove').onclick=()=>{removeImage();status('Attachment removed.')};
$('refresh').onclick=async()=>{try{const r=await fetch('/screenshots');const j=await r.json();if(!r.ok)throw Error(j.error);const sel=$('screenshots');sel.replaceChildren(new Option('Select a screenshot',''));for(const f of j.files)sel.add(new Option(f.name,f.id));status(j.files.length?'Choose a screenshot, then click Attach image.':'No locally available PNG or JPG screenshots found. Use Attach image to choose another file.')}catch(e){status(e.message)}};
$('attach').onclick=async()=>{if(!$('screenshots').value)return status('Select a screenshot first.');try{const r=await fetch('/image?id='+encodeURIComponent($('screenshots').value));if(!r.ok){const j=await r.json();throw Error(j.error)}await imageFrom(await r.blob())}catch(e){status(e.message)}};
$('send').onclick=async()=>{const text=$('prompt').value.trim();if(busy||(!text&&!attachment))return;const user={role:'user',text:text||'Describe this image.',image:attachment};history.push(user);render();$('prompt').value='';removeImage();setBusy(true);status('Waiting for your local model. CPU processing may take several minutes.');try{const recent=history.slice(-6);const messages=[{role:'system',content:$('system').value.slice(0,12000)},...recent.map((m,i)=>({role:m.role,content:m.image&&i===recent.length-1?[{type:'text',text:m.text},{type:'image_url',image_url:{url:m.image}}]:m.text}))];const r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({messages})});const j=await r.json();if(!r.ok)throw Error(j.error);history.push({role:'assistant',text:j.text,reasoning:j.reasoning||''});render();status('Response finished.')}catch(e){history.pop();$('prompt').value=user.text;if(user.image){attachment=user.image;$('preview').src=attachment;$('preview').hidden=false}render();status('Request failed: '+e.message)}finally{setBusy(false);$('prompt').focus()}};
$('prompt').onkeydown=e=>{if(e.ctrlKey&&e.key==='Enter')$('send').click()};
$('clear').onclick=()=>{if(busy)return;history=[];render();removeImage();status('Chat cleared. The model stays loaded.')};
$('export').onclick=()=>{const blob=new Blob([JSON.stringify({exported:new Date().toISOString(),model:'qwen',instructions:$('system').value,messages:history},null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='qwen-chat-'+new Date().toISOString().replaceAll(':','-')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
</script></body></html>'''


def screenshot_files():
    if not SCREENSHOTS.is_dir():
        raise ValueError("Screenshot folder was not found. Use Attach image to choose a local file instead.")
    root = SCREENSHOTS.resolve()
    candidates = []
    with os.scandir(SCREENSHOTS) as entries:
        for entry in entries:
            try:
                if Path(entry.name).suffix.lower() not in EXTENSIONS or not entry.is_file(follow_symlinks=False):
                    continue
                candidates.append((entry.stat(follow_symlinks=False).st_mtime, Path(entry.path)))
            except OSError:
                continue
    candidates.sort(key=lambda item: item[0], reverse=True)
    result = []
    for _, p in candidates[:20]:
        try:
            resolved = p.resolve(strict=True)
            if resolved.parent != root:
                continue
            key = hashlib.sha256(str(resolved).encode()).hexdigest()
            FILES[key] = resolved
            result.append({"id": key, "name": p.name})
        except OSError:
            continue
    return result


def validate_messages(messages):
    if not isinstance(messages, list) or not 1 <= len(messages) <= 7:
        raise ValueError("Send a system instruction and no more than six chat messages.")
    for m in messages:
        if not isinstance(m, dict) or m.get("role") not in {"system", "user", "assistant"}:
            raise ValueError("Invalid message role.")
        content = m.get("content")
        if isinstance(content, str):
            if len(content) > 120000:
                raise ValueError("Message is too long. Shorten it or clear chat.")
            continue
        if m["role"] != "user" or not isinstance(content, list) or len(content) > 2:
            raise ValueError("Invalid message content.")
        for part in content:
            if not isinstance(part, dict):
                raise ValueError("Invalid content part.")
            if part.get("type") == "text" and isinstance(part.get("text"), str):
                continue
            if part.get("type") == "image_url" and isinstance(part.get("image_url"), dict):
                url = part["image_url"].get("url", "")
                if isinstance(url, str) and url.startswith("data:image/jpeg;base64,"):
                    base64.b64decode(url.split(",", 1)[1], validate=True)
                    continue
            raise ValueError("Only text and locally attached JPEG data are accepted; external image URLs are disabled.")
    return messages


def native_payload(messages):
    """Bounded, stateless transcript avoids accumulating server-side image history."""
    instructions = "\n".join(m["content"] for m in messages if m["role"] == "system")
    transcript = []
    images = []
    for m in messages:
        if m["role"] == "system":
            continue
        content = m["content"]
        if isinstance(content, str):
            text = content
        else:
            text = "\n".join(p["text"] for p in content if p["type"] == "text")
            images = [{"type": "image", "data_url": p["image_url"]["url"]}
                      for p in content if p["type"] == "image_url"]
        transcript.append({"speaker": m["role"], "text": text})
    context = "Here is the recent conversation as JSON. Answer the final user message, using earlier messages only as context.\n" + json.dumps(transcript, ensure_ascii=False)
    return {"model": "qwen", "system_prompt": instructions,
            "input": [{"type": "text", "content": context}] + images,
            "stream": False, "reasoning": "off", "store": False,
            "max_output_tokens": 1024}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # Do not log chat content, filenames, or query strings.
        print("Local browser request:", self.command, args[1] if len(args) > 1 else "")

    def send_bytes(self, data, content_type="application/json", code=200):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def json_reply(self, obj, code=200):
        self.send_bytes(json.dumps(obj).encode(), code=code)

    def allowed_host(self):
        return self.headers.get("Host") in {f"{HOST}:{PORT}", f"localhost:{PORT}"}

    def do_GET(self):
        if not self.allowed_host():
            return self.json_reply({"error": "Open this app at http://127.0.0.1:8765"}, 403)
        parsed = urlsplit(self.path)
        try:
            if parsed.path == "/":
                return self.send_bytes(PAGE.encode(), "text/html; charset=utf-8")
            if parsed.path == "/screenshots":
                return self.json_reply({"files": screenshot_files()})
            if parsed.path == "/image":
                key = parse_qs(parsed.query).get("id", [""])[0]
                p = FILES.get(key)
                if p is None or p.resolve().parent != SCREENSHOTS.resolve() or p.suffix.lower() not in EXTENSIONS or not p.is_file():
                    return self.json_reply({"error": "Unknown screenshot. Refresh the screenshot list."}, 404)
                if p.stat().st_size > 40 * 1024 * 1024:
                    raise ValueError("Screenshot exceeds 40 MB. Choose a smaller file.")
                return self.send_bytes(p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream")
            return self.json_reply({"error": "Not found"}, 404)
        except (OSError, ValueError) as e:
            return self.json_reply({"error": str(e)}, 400)

    def do_POST(self):
        origin = self.headers.get("Origin")
        if not self.allowed_host() or origin != "http://" + self.headers.get("Host", ""):
            return self.json_reply({"error": "Only requests from this local browser page are accepted."}, 403)
        if self.path != "/chat":
            return self.json_reply({"error": "Not found"}, 404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                return self.json_reply({"error": "Request must be smaller than 12 MB."}, 413)
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise ValueError("Expected JSON.")
            body = json.loads(self.rfile.read(size))
            messages = validate_messages(body.get("messages"))
            payload = json.dumps(native_payload(messages)).encode()
            req = Request(UPSTREAM, data=payload, headers={"Content-Type": "application/json"})
            with urlopen(req, timeout=600) as response:
                result = json.load(response)
            outputs = result["output"]
            self.json_reply({"text": "\n\n".join(o["content"] for o in outputs if o["type"] == "message") or "[No final answer returned. Try a shorter request.]",
                             "reasoning": "\n\n".join(o["content"] for o in outputs if o["type"] == "reasoning")})
        except HTTPError as e:
            detail = e.read(12000).decode(errors="replace")
            self.json_reply({"error": f"LM Studio returned HTTP {e.code}: {detail}"}, 502)
        except URLError as e:
            self.json_reply({"error": "Cannot reach LM Studio. In another Ubuntu terminal run lms server start, and ensure qwen is loaded. Details: " + str(e.reason)}, 502)
        except TimeoutError:
            self.json_reply({"error": "The local model did not respond within 10 minutes. It may still be processing; check LM Studio before retrying."}, 504)
        except (ValueError, KeyError, TypeError, OSError) as e:
            self.json_reply({"error": str(e)}, 400)


if __name__ == "__main__":
    print("Open http://127.0.0.1:8765 in your Windows browser.")
    print("Keep this terminal open. Ctrl+C stops this browser helper, not LM Studio.")
    print("LM Studio must already serve qwen at http://127.0.0.1:1234")
    try:
        ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        print("\nBrowser helper stopped.")
