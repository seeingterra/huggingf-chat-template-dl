import json
import re
from typing import Optional

from PySide6.QtCore import QObject, Signal, QRunnable
from huggingface_hub import HfApi, hf_hub_download
import requests
from bs4 import BeautifulSoup


class WorkerSignals(QObject):
    error = Signal(str)
    finished = Signal()
    resultsReady = Signal(list)
    templateReady = Signal(str, str)  # modelId, template


class _BaseRunnable(QRunnable):
    def __init__(self):
        super().__init__()
        self.signals = WorkerSignals()


class SearchWorker(_BaseRunnable):
    def __init__(self, query: str, token: Optional[str]):
        super().__init__()
        self.query = query
        self.token = token

    def _infer_name_from_meta(self, mid: str, tags) -> str:
        base = (mid or "").lower()
        tags_s = " ".join(tags or []).lower() if tags else ""
        hay = base + " " + tags_s
        if any(k in hay for k in ["qwen"]):
            return "Qwen"
        if any(k in hay for k in ["mistral", "mixtral"]):
            return "Mistral"
        if any(k in hay for k in ["llama", "alpaca", "inst"]):
            return "LLaMA/Alpaca"
        if any(k in hay for k in ["chatml", "openai", "gpt"]):
            return "OpenAI-ChatML"
        if any(k in hay for k in ["vicuna"]):
            return "Vicuna"
        if any(k in hay for k in ["zephyr"]):
            return "Zephyr"
        return ""

    def run(self):
        try:
            api = HfApi(token=self.token)
            query = self.query or None
            merged = {}

            # Broad search
            try:
                broad = api.list_models(
                    search=query,
                    sort="downloads",
                    direction=-1,
                    limit=50,
                )
            except Exception:
                broad = []

            # Chat-biased search
            try:
                chatty = api.list_models(
                    search=query,
                    filter="text-generation",
                    sort="downloads",
                    direction=-1,
                    limit=50,
                )
            except Exception:
                chatty = []

            for m in list(broad) + list(chatty):
                if getattr(m, "id", None) and m.id not in merged:
                    merged[m.id] = m

            results = list(merged.values())

            # Lightweight fuzzy filter over id+tags
            if self.query:
                tokens = [t for t in re.split(r"\s+", self.query.strip()) if t]
                def matches(m):
                    base = (m.id or "").lower()
                    tags = " ".join(getattr(m, "tags", []) or []).lower()
                    hay = base + " " + tags
                    return all(tok.lower() in hay for tok in tokens)
                filtered = [m for m in results if matches(m)]
                if len(filtered) >= 10 or len(results) <= 20:
                    results = filtered or results

            out = []
            for m in results:
                info = {
                    "modelId": m.id,
                    "name": m.id.split("/")[-1],
                    "author": m.id.split("/")[0] if "/" in m.id else "",
                    "likes": getattr(m, "likes", 0) or 0,
                    "downloads": getattr(m, "downloads", 0) or 0,
                    "lastModified": str(getattr(m, "lastModified", "") or ""),
                    "hasTemplate": False,
                    "templateName": self._infer_name_from_meta(getattr(m, 'id', ''), getattr(m, 'tags', [])) or "Unknown",
                    "templatePreview": None,
                }
                out.append(info)

            # Probe top results for tokenizer/config presence
            try:
                topN = min(25, len(results))
                for i in range(topN):
                    mid = results[i].id
                    try:
                        mi = api.model_info(mid)
                        sibs = getattr(mi, 'siblings', None) or []
                        names = {s.rfilename for s in sibs}
                        if 'tokenizer.json' in names or 'tokenizer_config.json' in names or 'config.json' in names:
                            out[i]['hasTemplate'] = True
                            if not out[i].get('templateName') or out[i]['templateName'] == 'Unknown':
                                out[i]['templateName'] = 'Detected'
                    except Exception:
                        continue
            except Exception:
                pass

            print(f"[SearchWorker] Found {len(out)} models for query='{self.query}'")
            self.signals.resultsReady.emit(out)
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.signals.error.emit(str(e))
        finally:
            self.signals.finished.emit()


class TemplateFetchWorker(_BaseRunnable):
    def __init__(self, model_id: str, token: Optional[str]):
        super().__init__()
        self.model_id = model_id
        self.token = token

    def run(self):
        try:
            tpl = self._get_template(self.model_id)
            if not tpl:
                raise RuntimeError("No chat_template found in tokenizer_config.json, tokenizer.json, config.json, or README")
            self.signals.templateReady.emit(self.model_id, tpl)
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.signals.error.emit(f"{self.model_id}: {e}")

    def _get_template(self, repo_id: str) -> Optional[str]:
        for filename in ("tokenizer.json", "tokenizer_config.json", "config.json"):
            try:
                path = hf_hub_download(repo_id=repo_id, filename=filename, token=self.token)
            except Exception:
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                tpl = data.get("chat_template")
                if tpl:
                    return tpl
                raw = json.dumps(data)
                m = re.search(r"chat_template\s*:\s*\"(.*?)\"", raw)
                if m:
                    return bytes(m.group(1), "utf-8").decode("unicode_escape")
            except Exception:
                continue
        # README fallback
        try:
            readme_path = hf_hub_download(repo_id=repo_id, filename="README.md", token=self.token)
            with open(readme_path, "r", encoding="utf-8", errors="ignore") as f:
                md = f.read()
            tpl = self._extract_template_from_readme(md)
            if tpl:
                return tpl
        except Exception:
            pass
        # Web page fallback: parse model page HTML for Chat template
        try:
            url = f"https://huggingface.co/{repo_id}"
            headers = {"User-Agent": "hf-template-finder/1.0"}
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
            r = requests.get(url, headers=headers, timeout=15)
            if r.ok:
                tpl = self._extract_template_from_html(r.text)
                if tpl:
                    return tpl
        except Exception:
            pass
        return None

    def _extract_template_from_readme(self, md: str) -> Optional[str]:
        if not md:
            return None
        text = md
        heading_re = re.compile(r"(?im)^(#{1,6})\s*(chat\s*template|prompt\s*template|conversation\s*template|chat\s*format|prompt\s*format)\b.*$")
        fence_re = re.compile(r"(?s)```(?:jinja|template|text|yaml|toml|markdown|md)?\n(.*?)\n```")
        m = heading_re.search(text)
        if m:
            start = m.end()
            fm = fence_re.search(text, pos=start)
            if fm:
                block = fm.group(1).strip()
                if self._looks_like_template(block):
                    return block
        for fm in fence_re.finditer(text):
            block = fm.group(1).strip()
            if self._looks_like_template(block):
                return block
        inline = re.findall(r"`([^`]{20,})`", text)
        for seg in inline:
            if self._looks_like_template(seg):
                return seg.strip()
        return None

    def _looks_like_template(self, s: str) -> bool:
        if not s:
            return False
        s2 = s.lower()
        if ("{%" in s and "%}" in s) or "{{" in s:
            return True
        for token in ("<|system|>", "<|user|>", "<|assistant|>", "### system:", "### user:", "### assistant:", "[INST]", "[/INST]"):
            if token.lower() in s2:
                return True
        if "messages" in s2 and ("assistant" in s2 or "user" in s2):
            return True
        return False

    def _extract_template_from_html(self, html: str) -> Optional[str]:
        try:
            soup = BeautifulSoup(html, "html.parser")
            # Strategy 1: specifically find the info area label/button
            # Example pattern: <p class="text-gray-500">Chat template</p> followed by a button opening a dialog
            candidates = []
            for p in soup.find_all('p', class_=lambda c: c and 'text-gray-500' in c):
                if 'chat template' in p.get_text(strip=True).lower():
                    candidates.append(p)
            # Also collect any node whose text contains 'Chat template'
            for node in soup.find_all(string=lambda t: isinstance(t, str) and 'chat template' in t.lower()):
                candidates.append(getattr(node, 'parent', None))

            visited = set()
            for cand in [c for c in candidates if c is not None]:
                if id(cand) in visited:
                    continue
                visited.add(id(cand))
                # Search within the same section/card for pre/code blocks
                section = cand
                for _ in range(4):
                    if section is None:
                        break
                    # Search descendants first
                    for pre in section.find_all('pre'):
                        txt = pre.get_text('\n').strip()
                        if self._looks_like_template(txt):
                            return txt
                    for code in section.find_all('code'):
                        txt = code.get_text('\n').strip()
                        if self._looks_like_template(txt):
                            return txt
                    # Move up a level to broaden the search
                    section = section.parent
                # Search following siblings limited range
                for sib in cand.find_all_next(limit=150):
                    pre = sib.find('pre') if hasattr(sib, 'find') else None
                    if pre:
                        txt = pre.get_text('\n').strip()
                        if self._looks_like_template(txt):
                            return txt
                    code = sib.find('code') if hasattr(sib, 'find') else None
                    if code:
                        txt = code.get_text('\n').strip()
                        if self._looks_like_template(txt):
                            return txt

            # Strategy 2: structured script blocks containing JSON (Next.js SSR data)
            def _find_in_obj(obj, key='chat_template'):
                try:
                    if isinstance(obj, dict):
                        if key in obj and isinstance(obj[key], (str,)):
                            return obj[key]
                        for v in obj.values():
                            res = _find_in_obj(v, key)
                            if res:
                                return res
                    elif isinstance(obj, list):
                        for v in obj:
                            res = _find_in_obj(v, key)
                            if res:
                                return res
                except Exception:
                    return None
                return None

            for script in soup.find_all('script'):
                sc = script.string or script.get_text() or ''
                if not sc:
                    continue
                # Try JSON parse
                js = sc.strip()
                if js.startswith('{') and js.endswith('}') or '"props"' in js or '"pageProps"' in js or 'chat_template' in js:
                    try:
                        data = json.loads(js)
                        val = _find_in_obj(data, 'chat_template')
                        if isinstance(val, str) and self._looks_like_template(val):
                            return val
                    except Exception:
                        # Fallback: regex extraction from the script text
                        if 'chat_template' in js:
                            m = re.search(r'chat_template\s*[:=]\s*"(.*?)"', js, re.S)
                            if m:
                                try:
                                    return bytes(m.group(1), 'utf-8').decode('unicode_escape')
                                except Exception:
                                    pass

            # Strategy 3: the exact class-based label
            for p in soup.find_all('p', class_=lambda c: c and 'text-gray-500' in c):
                if 'chat template' in (p.get_text(strip=True) or '').lower():
                    # Look forward for a nearby code/pre
                    for sib in p.find_all_next(limit=200):
                        if getattr(sib, 'name', '') in ('pre', 'code'):
                            txt = sib.get_text('\n').strip()
                            if self._looks_like_template(txt):
                                return txt

            # Strategy 4: regex after the label in raw HTML
            m = re.search(r'(?is)class\s*=\s*"[^"]*text-gray-500[^"]*"[^>]*>\s*chat\s*template\s*<.*?(<pre[^>]*>.*?</pre>|<code[^>]*>.*?</code>)', html)
            if m:
                snippet = m.group(1)
                # Strip tags to get text
                try:
                    sub = BeautifulSoup(snippet, 'html.parser')
                    txt = sub.get_text('\n').strip()
                    if self._looks_like_template(txt):
                        return txt
                except Exception:
                    pass

            # Strategy 5: any <pre> with jinja-like
            for pre in soup.find_all("pre"):
                txt = pre.get_text("\n").strip()
                if self._looks_like_template(txt):
                    return txt
            return None
        except Exception:
            return None
