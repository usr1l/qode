#!/usr/bin/env python3
"""Qode: a local browser client for Codex and a configured local model."""
import argparse
import base64
import hashlib
import json
import mimetypes
import os
import threading
import time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from local_harness import Runtime, RuntimeConfig
from local_harness.network import NetworkPolicy
from local_harness.runtime import BusyError, CancelledError

HOST, PORT = "127.0.0.1", 8765
SCREENSHOTS = Path("/mnt/c/Users/zheng/OneDrive/Pictures/Screenshots 1")
MAX_BODY = 12 * 1024 * 1024
FILES = {}
EXTENSIONS = {".png", ".jpg", ".jpeg"}

PAGE = r'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="dark"><title>Qode</title>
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
#stop{border-color:#ad817b;color:#efc0b9}
#session{width:100%;padding:8px;border:1px solid var(--line);border-radius:7px;background:var(--field)}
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
<div><h1>Qode</h1><p class="subtitle" id="runtime-summary">Checking local runtime...</p></div>
<div class="actions"><button id="clear" class="secondary">New chat</button><button id="export" class="secondary">Export chat</button></div>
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
<button id="stop" disabled>Stop</button>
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
<p class="note">Codex maintains the conversation in a local session. The configured model controls reasoning and context limits. Keep your local model service running; this application does not load or switch models.</p>
<p class="note">The visible transcript is kept in this page until exported. Native sessions remain on this device. A resumed session retains model context; it does not reload earlier messages into this page.</p>
</div></details>
<details><summary>Resume a conversation</summary><div class="details-body">
<label for="session">Local conversation ID</label><input id="session" maxlength="128" placeholder="An ID from this application's previous session">
<button id="resume">Use conversation</button><p class="note">Copy this ID to continue later. New chat starts another session without deleting the previous one. Only sessions created in this application's private runtime profile can be resumed.</p>
</div></details>
<details><summary>Network access</summary><div class="details-body">
<label for="network">Internet features</label><select id="network"><option value="auto">Auto: use internet when available</option><option value="offline">Offline: disable internet features</option></select>
<button id="network-apply">Apply for this session</button><p class="note" id="network-status"></p>
<p class="note">Auto checks connectivity without sending prompts and falls back to offline operation. Your model stays local in both modes. This initial integration does not expose web search or network tools to the model. Telemetry stays disabled. Save a default through the application's configuration file.</p>
</div></details>
</div>
<footer class="footer">Local Codex runtime with your configured local model. Internet access follows your network setting.</footer>
</main>
<script>
const $=id=>document.getElementById(id);let history=[],attachment=null,busy=false,sessionId=null,runtimeInfo={};
function status(s){$('status').textContent=s}
function setBusy(b){busy=b;['send','clear','attach','refresh','remove','file','screenshots','prompt','system','resume','session','network','network-apply'].forEach(id=>$(id).disabled=b);$('stop').disabled=!b}
function useSession(id){sessionId=id||null;$('session').value=sessionId||''}
async function refreshRuntime(){try{const r=await fetch('/status');const j=await r.json();if(!r.ok)throw Error(j.error);runtimeInfo=j;const n=j.network||{};$('runtime-summary').textContent=[j.model||'Local model','Codex '+(j.version||'unavailable'),j.ready?'Runtime ready':'Runtime unavailable',n.effective||''].filter(Boolean).join(' · ');$('network-status').textContent=n.reason||'';if(!busy)$('network').value=n.mode||'auto';if(busy&&j.busy){const p=j.active_progress||{};const action=j.cancel_requested?'Cancelling the submitted request':p.phase==='checking_network'?'Checking internet availability':p.phase==='starting_runtime'?'Starting the local runtime':'Working with your local model';status(action+(p.elapsed_seconds!=null?' ('+Math.round(p.elapsed_seconds)+' seconds)':'')+'. Stop cancels the submitted request.')}}catch(e){$('runtime-summary').textContent='Runtime unavailable: '+e.message}}
function render(){const box=$('chat');box.replaceChildren();for(const m of history){const div=document.createElement('div');div.className='message '+m.role;const role=document.createElement('div');role.className='role';role.textContent=m.role==='user'?'You':m.interrupted?'Qode (interrupted)':'Qode';div.append(role);if(m.image){const im=document.createElement('img');im.src=m.image;im.alt='Submitted image';div.append(im)}const t=document.createElement('div');t.className='message-content';t.textContent=m.text;div.append(t);if(m.reasoning){const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('div');s.textContent='Model reasoning output';p.textContent=m.reasoning;d.append(s,p);div.append(d)}box.append(div)}box.scrollTop=box.scrollHeight}
async function imageFrom(file){if(busy)return;if(!file.type.startsWith('image/'))throw Error('Choose an image file.');if(file.size>40*1024*1024)throw Error('Image is larger than 40 MB. Choose a smaller image.');const url=URL.createObjectURL(file);try{const im=new Image();im.src=url;await im.decode();const scale=Math.min(1,1280/Math.max(im.width,im.height));const c=document.createElement('canvas');c.width=Math.max(1,Math.round(im.width*scale));c.height=Math.max(1,Math.round(im.height*scale));const ctx=c.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,c.width,c.height);ctx.drawImage(im,0,0,c.width,c.height);attachment=c.toDataURL('image/jpeg',.88);$('preview').src=attachment;$('preview').hidden=false;status('Image attached. Add a question and press Send.')}finally{URL.revokeObjectURL(url)}}
$('file').onchange=async e=>{try{if(e.target.files[0])await imageFrom(e.target.files[0])}catch(e){status(e.message)}};
$('prompt').addEventListener('paste',async e=>{const item=Array.from(e.clipboardData.items).find(i=>i.type.startsWith('image/'));if(item){e.preventDefault();try{await imageFrom(item.getAsFile())}catch(err){status(err.message)}}});
function removeImage(){attachment=null;$('preview').hidden=true;$('preview').removeAttribute('src');$('file').value=''}
$('remove').onclick=()=>{removeImage();status('Attachment removed.')};
$('refresh').onclick=async()=>{try{const r=await fetch('/screenshots');const j=await r.json();if(!r.ok)throw Error(j.error);const sel=$('screenshots');sel.replaceChildren(new Option('Select a screenshot',''));for(const f of j.files)sel.add(new Option(f.name,f.id));status(j.files.length?'Choose a screenshot, then click Attach image.':'No locally available PNG or JPG screenshots found. Use Attach image to choose another file.')}catch(e){status(e.message)}};
$('attach').onclick=async()=>{if(!$('screenshots').value)return status('Select a screenshot first.');try{const r=await fetch('/image?id='+encodeURIComponent($('screenshots').value));if(!r.ok){const j=await r.json();throw Error(j.error)}await imageFrom(await r.blob())}catch(e){status(e.message)}};
$('send').onclick=async()=>{const text=$('prompt').value.trim();if(busy||(!text&&!attachment))return;const user={role:'user',text:text||'Describe this image.',image:attachment};history.push(user);render();$('prompt').value='';removeImage();setBusy(true);status('Waiting for your local model.');try{const r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt:user.text,instructions:$('system').value,session_id:sessionId,images:user.image?[user.image]:[]})});const j=await r.json();if(j.session_id)useSession(j.session_id);if(j.interruption){if(j.partial_text){history.push({role:'assistant',text:j.partial_text,interrupted:true});render()}status(j.error+(j.session_id?' Send a message or "continue" to use this conversation.':''));return}if(!r.ok)throw Error(j.error);history.push({role:'assistant',text:j.text,reasoning:j.reasoning||''});render();status('Response finished. Conversation saved locally.')}catch(e){status('Turn did not finish: '+e.message+' The attempted message may remain in the native session; no retry was sent.')}finally{setBusy(false);refreshRuntime();$('prompt').focus()}};
$('prompt').onkeydown=e=>{if(e.ctrlKey&&e.key==='Enter')$('send').click()};
$('clear').onclick=()=>{if(busy)return;history=[];render();removeImage();useSession(null);status('New conversation. Previous native sessions remain saved locally.')};
$('resume').onclick=()=>{if(busy)return;const id=$('session').value.trim();if(!id)return status('Enter a saved conversation ID.');useSession(id);history=[];render();status('The next message will continue that native session. Earlier messages are not displayed here.')};
$('stop').onclick=async()=>{if(!busy)return;try{const r=await fetch('/cancel',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});const j=await r.json();if(!r.ok)throw Error(j.error);if(busy)status(j.cancelled?'Cancellation requested.':'No active request.')}catch(e){status('Cannot cancel: '+e.message)}};
$('network-apply').onclick=async()=>{try{const r=await fetch('/network',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:$('network').value})});const j=await r.json();if(!r.ok)throw Error(j.error);status('Network mode updated for this application session.');refreshRuntime()}catch(e){status(e.message)}};
$('export').onclick=()=>{const blob=new Blob([JSON.stringify({exported:new Date().toISOString(),model:runtimeInfo.model||'',session_id:sessionId,instructions:$('system').value,messages:history},null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='local-chat-'+new Date().toISOString().replaceAll(':','-')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
refreshRuntime();setInterval(()=>{if(busy)refreshRuntime()},1500);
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


def validate_chat(body):
    if not isinstance(body, dict):
        raise ValueError("Expected a JSON object.")
    if set(body) - {"prompt", "instructions", "session_id", "images"}:
        raise ValueError("Unknown chat setting.")
    prompt, instructions = body.get("prompt"), body.get("instructions", "")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 120000:
        raise ValueError("Send a nonempty prompt of at most 120,000 characters.")
    if not isinstance(instructions, str) or len(instructions) > 12000:
        raise ValueError("Instructions must contain at most 12,000 characters.")
    images = body.get("images", [])
    if not isinstance(images, list) or len(images) > 1:
        raise ValueError("Attach at most one image per message.")
    for image in images:
        if not isinstance(image, str) or not image.startswith("data:image/jpeg;base64,"):
            raise ValueError("Only locally attached JPEG images are accepted.")
        base64.b64decode(image.split(",", 1)[1], validate=True)
    session = body.get("session_id")
    if session is not None and (not isinstance(session, str) or len(session) > 128):
        raise ValueError("Invalid conversation ID.")
    return prompt, instructions, session, images


class HarnessServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, runtime, network=None):
        self.runtime = runtime
        self.network = network or NetworkPolicy("offline")
        self._request_lock = threading.RLock()
        self._active_request = None
        self._network_status = self.network.status()
        super().__init__(address, Handler)

    def status(self):
        with self._request_lock:
            state = dict(self.runtime.status())
            request = self._active_request
            if request is not None:
                state["cancel_requested"] = request["cancel"].is_set()
                if not state.get("busy"):
                    state["active_progress"] = {
                        "phase": request["phase"],
                        "elapsed_seconds": round(time.monotonic() - request["started"], 1),
                    }
                state["busy"] = True
                # A status poll must not wait on the active connectivity probe.
                state["network"] = dict(self._network_status)
                return state
        state["network"] = self.network.status(refresh=True)
        return state

    def set_network_mode(self, mode):
        with self._request_lock:
            if self._active_request is not None or self.runtime.status().get("busy"):
                raise BusyError("Finish or stop the active request before changing network mode.")
            self.network.set_mode(mode)
            self._network_status = self.network.status(refresh=True)
            return dict(self._network_status)

    def cancel(self):
        with self._request_lock:
            request = self._active_request
            if request is not None:
                request["cancel"].set()
            # Keep the reservation while stopping, so this cannot cancel a later turn.
            cancelled = self.runtime.cancel()
            return request is not None or cancelled

    def chat(self, prompt, instructions, *, session_id=None, images=None):
        request = {"cancel": threading.Event(), "started": time.monotonic(),
                   "phase": "checking_network"}
        with self._request_lock:
            if self._active_request is not None or self.runtime.status().get("busy"):
                raise BusyError("Another request is active. Finish or stop it first.")
            self._active_request = request
        try:
            network = self.network.status(refresh=True)
            with self._request_lock:
                self._network_status = network
                if request["cancel"].is_set():
                    raise CancelledError("Request cancelled before model submission.")
                self.runtime.set_network_access(network["effective"] == "online")
                request["phase"] = "starting_runtime"
            # The same Event closes the gap between preflight and native startup.
            return self.runtime.chat(prompt, instructions, session_id=session_id,
                                     images=images, cancel_event=request["cancel"])
        finally:
            with self._request_lock:
                self._active_request = None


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
        port = self.server.server_address[1]
        return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def do_GET(self):
        if not self.allowed_host():
            return self.json_reply({"error": "Open this app at http://127.0.0.1:8765"}, 403)
        parsed = urlsplit(self.path)
        try:
            if parsed.path == "/":
                return self.send_bytes(PAGE.encode(), "text/html; charset=utf-8")
            if parsed.path == "/health":
                return self.json_reply({"application": "local-llm-harness", "checkout": str(Path(__file__).resolve().parent)})
            if parsed.path == "/status":
                return self.json_reply(self.server.status())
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
        if self.path not in {"/chat", "/cancel", "/network"}:
            return self.json_reply({"error": "Not found"}, 404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                return self.json_reply({"error": "Request must be smaller than 12 MB."}, 413)
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise ValueError("Expected JSON.")
            body = json.loads(self.rfile.read(size))
            if self.path == "/network":
                if not isinstance(body, dict) or set(body) != {"mode"}:
                    raise ValueError("Specify only network mode.")
                return self.json_reply(self.server.set_network_mode(body["mode"]))
            if self.path == "/cancel":
                if body != {}:
                    raise ValueError("Cancellation accepts an empty JSON object.")
                return self.json_reply({"cancelled": self.server.cancel()})
            prompt, instructions, session, images = validate_chat(body)
            result = self.server.chat(prompt, instructions, session_id=session, images=images)
            self.json_reply(result)
        except (ValueError, KeyError, TypeError, OSError) as e:
            self.json_reply({"error": str(e)}, 400)
        except CancelledError as e:
            self.json_reply({"error": str(e), "session_id": e.session_id,
                             "partial_text": e.partial_text, "interruption": e.interruption}, e.status_code)
        except Exception as e:
            # Runtime exceptions contain bounded public errors, never raw prompts.
            code = getattr(e, "status_code", 502)
            self.json_reply({"error": str(e), "session_id": getattr(e, "session_id", None)}, code)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="Path to the application's JSON configuration")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    config = RuntimeConfig.from_env(args.config)
    runtime = Runtime(config)
    runtime.start()
    server = HarnessServer((HOST, args.port), runtime, NetworkPolicy(config.network_mode))
    print(f"Open Qode at http://127.0.0.1:{args.port} in your browser.")
    print("Keep this terminal open. Ctrl+C stops this browser helper, not LM Studio.")
    print("The configured local model server must already be running.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBrowser helper stopped.")
    finally:
        server.cancel()
        close = getattr(runtime, "close", None)
        if close:
            close()
        server.server_close()
