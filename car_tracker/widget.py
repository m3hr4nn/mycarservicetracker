"""Glassmorphism Telegram widget: fixed HTML/CSS/JS code + compact JSON state.

The widget code never changes; the bot writes the per-message state with
``editMessageWidgetData`` and the widget redraws itself from ``chatData``.
Keep the markup inside Telegram's widget profile (see /bots/widgets) and under
4096 bytes after zlib level 9 compression.
"""

import html as html_lib
import json
import zlib

MAX_STATE_BYTES = 1024
MAX_HTML_BYTES = 32768
MAX_COMPRESSED_BYTES = 4096

TONE_PRIMARY = 1
TONE_SUCCESS = 2
TONE_DANGER = 3

WIDGET_HTML = """<style>
*{box-sizing:border-box}
:root{color-scheme:light dark}
body{margin:0;padding:0;font:var(--tg-text-font-size,15px)/var(--tg-text-line-height,1.35) system-ui,sans-serif;color:light-dark(#171438,#fff);background:linear-gradient(135deg,light-dark(#dbeafe,#14103a),light-dark(#ede9fe,#2d1b69) 48%,light-dark(#cffafe,#0b4f63))}
.bg{position:fixed;top:0;left:0;right:0;bottom:0;overflow:hidden;z-index:0;pointer-events:none}
.o{position:absolute;display:block;border-radius:50%;filter:blur(26px);opacity:.7}
.o1{width:170px;height:170px;top:-50px;left:-45px;background:light-dark(#a78bfa,#8b5cf6)}
.o2{width:190px;height:190px;right:-55px;bottom:-70px;background:light-dark(#67e8f9,#22d3ee);opacity:.55}
.wrap{position:relative;z-index:1;padding:8px 8px calc(8px + env(safe-area-inset-bottom,0px))}
.sheet{display:flex;flex-direction:column;border-radius:20px;padding:10px;background:light-dark(rgba(255,255,255,.5),rgba(255,255,255,.1));border:1px solid light-dark(rgba(255,255,255,.85),rgba(255,255,255,.24));box-shadow:0 14px 34px light-dark(rgba(30,27,75,.18),rgba(0,0,0,.4)),inset 0 1px 0 light-dark(#fff,rgba(255,255,255,.3));backdrop-filter:blur(18px)}
#app{display:flex;flex-direction:column;gap:8px}
.hd{display:flex;align-items:center;gap:9px;padding:0 2px}
.lg{flex:none;width:32px;height:32px;border-radius:11px;display:grid;place-items:center;font-size:17px;background:linear-gradient(135deg,#7c3aed,#06b6d4);box-shadow:0 6px 14px rgba(109,40,217,.4),inset 0 1px 0 rgba(255,255,255,.45)}
.tx{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px}
.ht{font-size:1em;font-weight:700;line-height:1.25}
.hs,.ts,.ft{color:light-dark(rgba(23,20,56,.68),rgba(255,255,255,.74))}
.hs{font-size:.8em;line-height:1.3}
.st{flex:none;font-size:.74em;font-weight:600;padding:3px 8px;border-radius:999px;background:light-dark(rgba(255,255,255,.65),rgba(255,255,255,.12));border:1px solid light-dark(rgba(255,255,255,.9),rgba(255,255,255,.2))}
.l{display:flex;flex-direction:column;gap:6px}
.it{display:flex;align-items:center;gap:8px;width:100%;margin:0;padding:7px 9px;border-radius:14px;text-align:start;color:inherit;font:inherit;background:linear-gradient(180deg,light-dark(rgba(255,255,255,.78),rgba(255,255,255,.14)),light-dark(rgba(255,255,255,.5),rgba(255,255,255,.05)));border:1px solid light-dark(rgba(255,255,255,.95),rgba(255,255,255,.17));box-shadow:inset 0 1px 0 light-dark(#fff,rgba(255,255,255,.22))}
.it.tap{cursor:pointer;transition:transform .15s}
.it.tap:active{transform:scale(.98)}
.ico{flex:none;width:32px;height:32px;border-radius:11px;display:grid;place-items:center;font-size:17px;background:light-dark(rgba(255,255,255,.85),rgba(255,255,255,.12));border:1px solid light-dark(#fff,rgba(255,255,255,.18))}
.tt{font-weight:600;font-size:.93em;line-height:1.3;overflow-wrap:anywhere}
.ts{font-size:.79em;line-height:1.35;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ts.tw{white-space:normal;overflow-wrap:anywhere}
.badge{flex:none;font-size:.74em;font-weight:600;padding:3px 7px;border-radius:999px;white-space:nowrap;border:1px solid light-dark(rgba(255,255,255,.9),rgba(255,255,255,.2));background:light-dark(rgba(255,255,255,.6),rgba(255,255,255,.1))}
.b1{background:light-dark(rgba(245,158,11,.22),rgba(251,191,36,.2));border-color:light-dark(rgba(217,119,6,.35),rgba(251,191,36,.45));color:light-dark(#92400e,#fde68a)}
.b2{background:light-dark(rgba(244,63,94,.18),rgba(244,63,94,.24));border-color:light-dark(rgba(225,29,72,.35),rgba(251,113,133,.5));color:light-dark(#9f1239,#fecdd3)}
.g{display:grid;grid-template-columns:1fr 1fr;gap:7px}
.a{display:flex;flex-direction:column;gap:7px}
.btn{display:flex;align-items:center;justify-content:center;gap:7px;width:100%;margin:0;padding:9px 11px;border-radius:13px;font:inherit;font-weight:600;font-size:.93em;line-height:1.25;color:inherit;cursor:pointer;transition:transform .12s,opacity .2s;border:1px solid light-dark(rgba(255,255,255,.95),rgba(255,255,255,.22));background:linear-gradient(180deg,light-dark(rgba(255,255,255,.82),rgba(255,255,255,.17)),light-dark(rgba(255,255,255,.55),rgba(255,255,255,.07)));box-shadow:inset 0 1px 0 light-dark(#fff,rgba(255,255,255,.25))}
.btn:active{transform:scale(.97)}
.btn.ld{opacity:.55}
.bi{font-size:1.05em;line-height:1}
.chip{flex-direction:column;gap:2px;min-height:50px;padding:7px 4px;border-radius:12px;font-size:.85em}
.t1{background:linear-gradient(135deg,#6d28d9,#0891b2);color:#fff;border-color:rgba(255,255,255,.32);box-shadow:0 8px 20px rgba(8,145,178,.35),inset 0 1px 0 rgba(255,255,255,.45)}
.t2{background:linear-gradient(135deg,#047857,#10b981);color:#fff;border-color:rgba(255,255,255,.32);box-shadow:0 8px 20px rgba(5,150,105,.32),inset 0 1px 0 rgba(255,255,255,.45)}
.t3{background:linear-gradient(135deg,#9f1239,#e11d48);color:#fff;border-color:rgba(255,255,255,.32);box-shadow:0 8px 20px rgba(225,29,72,.28),inset 0 1px 0 rgba(255,255,255,.4)}
.ft{margin:0;padding:0 2px;font-size:.76em;text-align:center;line-height:1.4}
.msg{display:none;margin:8px 6px 0;padding:8px 12px;border-radius:12px;font-size:.82em;text-align:center;background:light-dark(rgba(255,255,255,.6),rgba(20,16,58,.55));border:1px solid light-dark(rgba(255,255,255,.8),rgba(255,255,255,.18));color:light-dark(#312e81,#fff);backdrop-filter:blur(10px)}
.msg.on{display:block}
</style><div class="bg"><i class="o o1"></i><i class="o o2"></i></div><div class="wrap"><main class="sheet"><div id="app"></div></main><div id="msg" class="msg"></div></div><script>
(function(){
var W=window.TelegramWidget,app=document.getElementById('app'),msg=document.getElementById('msg'),lang='en';
var TXT={fa:{busy:'در حال ارسال…',rate:'کمی صبر کنید و دوباره بزنید.',err:'ارتباط برقرار نشد؛ دوباره بزنید.',exp:'این دکمه منقضی شده است.'},en:{busy:'Sending…',rate:'Too fast — try again in a moment.',err:'Connection failed — please try again.',exp:'This button has expired.'}};
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function toast(t){msg.textContent=t||'';msg.className='msg'+(t?' on':'');}
function btn(b,cls){var t=b[2];return '<button class="'+cls+(t?' t'+t:'')+'" data-a="'+esc(b[1]||'')+'">'+(b[3]?'<span class="bi">'+esc(b[3])+'</span>':'')+'<span>'+esc(b[0])+'</span></button>';}
function item(c){var s=c[2]||'';var inner='<span class="ico">'+esc(c[0])+'</span><span class="tx"><b class="tt">'+esc(c[1])+'</b>'+(s?'<span class="'+(s.length>34?'ts tw':'ts')+'">'+esc(s)+'</span>':'')+'</span>'+(c[3]?'<span class="badge b'+(c[4]||0)+'">'+esc(c[3])+'</span>':'');return c[5]?'<button class="it tap" data-a="'+esc(c[5])+'">'+inner+'</button>':'<div class="it">'+inner+'</div>';}
function draw(){var s={};try{s=JSON.parse(W.chatData)||{};}catch(e){}lang=s.l==='fa'?'fa':'en';document.documentElement.lang=lang;document.documentElement.dir=lang==='fa'?'rtl':'ltr';var h='';if(s.h){h+='<header class="hd"><span class="lg">🚗</span><span class="tx"><b class="ht">'+esc(s.h[0])+'</b>'+(s.h[1]?'<span class="hs">'+esc(s.h[1])+'</span>':'')+'</span>'+(s.h[2]?'<span class="st">'+esc(s.h[2])+'</span>':'')+'</header>';}if(s.c&&s.c.length){h+='<div class="l">'+s.c.map(item).join('')+'</div>';}if(s.g&&s.g.length){h+='<div class="g">'+s.g.map(function(b){return btn(b,'btn chip');}).join('')+'</div>';}if(s.a&&s.a.length){h+='<div class="a">'+s.a.map(function(b){return btn(b,'btn');}).join('')+'</div>';}if(s.f){h+='<p class="ft">'+esc(s.f)+'</p>';}app.innerHTML=h;toast('');if(W.ready)W.ready();}
function tap(a,el){if(el.classList.contains('ld'))return;if(W.HapticFeedback)W.HapticFeedback.selectionChanged();el.classList.add('ld');toast(TXT[lang].busy);W.request(a).then(function(r){var d={};if(r&&r.result){try{d=JSON.parse(r.result)||{};}catch(e){}}toast(d.e?TXT[lang].exp:'');},function(e){toast(e&&e.code==='RATE_LIMITED'?TXT[lang].rate:e&&e.code==='NOT_ALLOWED'?TXT[lang].exp:TXT[lang].err);}).then(function(){el.classList.remove('ld');});}
app.addEventListener('click',function(e){var n=e.target;while(n&&n!==app){if(n.getAttribute&&n.getAttribute('data-a')){e.preventDefault();tap(n.getAttribute('data-a'),n);return;}n=n.parentNode;}});
W.onEvent('chatDataChanged',draw);
draw();
})();
</script>"""


def compressed_size(text=WIDGET_HTML):
    return len(zlib.compress(text.encode("utf-8"), 9))


def state_json(state):
    return json.dumps(state, ensure_ascii=False, separators=(",", ":"))


def state_size(state):
    return len(state_json(state).encode("utf-8"))


def _trim_tail(values):
    """Drop empty optional values at the end of a button/card tuple."""
    values = list(values)
    while values and values[-1] in (None, "", 0):
        values.pop()
    return values


class Screen:
    """One widget screen: the compact state, the caption and its fallback."""

    __slots__ = ("state", "caption")

    def __init__(self, state, caption):
        self.state = state
        self.caption = caption


def _text_refs(state):
    """Every mutable string in a state, as (container, key) references."""
    refs = []
    if isinstance(state.get("f"), str):
        refs.append((state, "f"))
    for index in range(len(state.get("h", ()))):
        if isinstance(state["h"][index], str):
            refs.append((state["h"], index))
    for group in ("c", "g", "a"):
        for row in state.get(group, ()):
            for index in range(len(row)):
                if isinstance(row[index], str):
                    refs.append((row, index))
    return refs


def _fit_state(state):
    """Keep the state inside 1024 bytes: shorten the longest texts first,
    then drop trailing optional blocks as a last resort."""
    while state_size(state) > MAX_STATE_BYTES:
        best, best_bytes = None, 0
        for container, key in _text_refs(state):
            value = container[key]
            text_bytes = len(value.encode("utf-8"))
            if text_bytes > best_bytes and len(value) > 4:
                best, best_bytes = (container, key), text_bytes
        if best is None:
            break
        container, key = best
        value = container[key]
        cut = max(4, int(len(value) * 0.7))
        container[key] = value[:cut].rstrip() + "…"
    while state_size(state) > MAX_STATE_BYTES and state.get("c"):
        state["c"].pop()
        if not state["c"]:
            state.pop("c")
    while state_size(state) > MAX_STATE_BYTES and state.get("g"):
        state["g"].pop()
        if not state["g"]:
            state.pop("g")
    if state_size(state) > MAX_STATE_BYTES and state.get("f"):
        state.pop("f")
    if state_size(state) > MAX_STATE_BYTES:
        raise ValueError("widget state exceeds 1024 bytes")


def build_screen(language, *, caption, head=None, cards=(), grid=(), actions=(), foot=None):
    """Build a widget screen state.

    head    = (title, subtitle, step)
    cards   = [(icon, title, sub, badge, badge_tone, action)]
    grid    = [(label, action, tone, icon)]
    actions = [(label, action, tone, icon)]
    """
    state = {"l": language}
    if head:
        state["h"] = _trim_tail(head)
    if cards:
        state["c"] = [_trim_tail(card) for card in cards]
    if grid:
        state["g"] = [_trim_tail(button) for button in grid]
    if actions:
        state["a"] = [_trim_tail(button) for button in actions]
    if foot:
        state["f"] = foot
    _fit_state(state)
    return Screen(state, caption)


_STYLE_BY_TONE = {TONE_PRIMARY: "primary", TONE_SUCCESS: "success", TONE_DANGER: "danger"}


def fallback_keyboard(state):
    """Inline keyboard mirroring the widget buttons for clients without widgets."""
    rows = []
    for card in state.get("c", []):
        action = card[5] if len(card) > 5 else ""
        if action:
            label = f"{card[0]} {card[1]}"
            if len(card) > 3 and card[3]:
                label += f" · {card[3]}"
            rows.append([{"text": label[:60], "callback_data": action}])
    grid = state.get("g", [])
    for index in range(0, len(grid), 2):
        row = []
        for button in grid[index:index + 2]:
            label = f"{button[3]} {button[0]}".strip() if len(button) > 3 else button[0]
            row.append({"text": label, "callback_data": button[1]})
        rows.append(row)
    for button in state.get("a", []):
        label = f"{button[3]} {button[0]}".strip() if len(button) > 3 else button[0]
        entry = {"text": label, "callback_data": button[1]}
        tone = button[2] if len(button) > 2 else 0
        if tone in _STYLE_BY_TONE:
            entry["style"] = _STYLE_BY_TONE[tone]
        rows.append([entry])
    return {"inline_keyboard": rows} if rows else None


def fallback_texts(screen):
    """Rich HTML and plain HTML texts that mirror a widget screen."""
    state = screen.state
    rich = []
    plain = []
    head = state.get("h")
    if head:
        rich.append(f"<h4>{html_lib.escape(head[0])}</h4>")
        plain.append(f"<b>{html_lib.escape(head[0])}</b>")
        if len(head) > 1 and head[1]:
            rich.append(f"<p>{html_lib.escape(head[1])}</p>")
            plain.append(html_lib.escape(head[1]))
    cards = state.get("c", [])
    if cards:
        rich.append("<ul>")
        for card in cards:
            title = html_lib.escape(card[1])
            sub = html_lib.escape(card[2]) if len(card) > 2 and card[2] else ""
            badge = html_lib.escape(card[3]) if len(card) > 3 and card[3] else ""
            line = f"{html_lib.escape(card[0])} <b>{title}</b>"
            if sub:
                line += f" — {sub}"
            if badge:
                line += f" ({badge})"
            rich.append(f"<li>{line}</li>")
            plain.append(f"{card[0]} {title}" + (f" — {sub}" if sub else "") + (f" ({badge})" if badge else ""))
        rich.append("</ul>")
    foot = state.get("f")
    if foot:
        rich.append(f"<p><i>{html_lib.escape(foot)}</i></p>")
        plain.append(f"<i>{html_lib.escape(foot)}</i>")
    return "".join(rich), "\n".join(plain)


def _rich_from_parts(title, lines=(), footer=None):
    """Rich HTML plus a plain fallback. ``lines`` may contain <b>/<code> tags
    that are valid in both rich and classic HTML modes."""
    rich = [f"<h4>{title}</h4>"]
    plain = [f"<b>{title}</b>"]
    for line in lines:
        rich.append(f"<p>{line}</p>")
        plain.append(line)
    if footer:
        rich.append(f"<p><i>{footer}</i></p>")
        plain.append(f"<i>{footer}</i>")
    return "".join(rich), "\n".join(plain)


class RichNotice:
    """A chat-independent rich/plain message template (prompts, help, notices)."""

    __slots__ = ("rich_html", "plain_html", "keyboard", "is_rtl")

    def __init__(self, rich_html, plain_html, keyboard=None, is_rtl=False):
        self.rich_html = rich_html
        self.plain_html = plain_html
        self.keyboard = keyboard
        self.is_rtl = is_rtl


def rich_notice(language, title, lines=(), footer=None, keyboard=None):
    """Formatted prompt / notice with graceful plain-text fallback."""
    rich, plain = _rich_from_parts(title, list(lines), footer)
    return RichNotice(rich, plain, keyboard, is_rtl=(language == "fa"))


def rich_entry(chat_id, notice):
    """Outbox entry for a RichNotice: sendRichMessage, falling back to sendMessage."""
    params = {
        "chat_id": chat_id,
        "rich_message": {"html": notice.rich_html, "is_rtl": notice.is_rtl},
    }
    fallback_params = {
        "chat_id": chat_id,
        "text": notice.plain_html,
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
    }
    if notice.keyboard:
        params["reply_markup"] = notice.keyboard
        fallback_params["reply_markup"] = notice.keyboard
    return {
        "method": "sendRichMessage",
        "params": params,
        "fallback": {"method": "sendMessage", "params": fallback_params, "fallback": None},
    }


def widget_payload(screen):
    return {
        "html": WIDGET_HTML,
        "caption": screen.caption,
        "allow_queries": True,
        "chat_data": state_json(screen.state),
    }


def widget_entry(chat_id, screen, remove_keyboard=False):
    """New glass dashboard message with rich-text and plain-text fallbacks."""
    params = {"chat_id": chat_id, **widget_payload(screen)}
    if remove_keyboard:
        params["reply_markup"] = {"remove_keyboard": True}
    keyboard = fallback_keyboard(screen.state)
    rich, plain = fallback_texts(screen)
    rich_params = {
        "chat_id": chat_id,
        "rich_message": {"html": rich, "is_rtl": (screen.state["l"] == "fa")},
    }
    plain_params = {
        "chat_id": chat_id,
        "text": plain,
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
    }
    if keyboard:
        rich_params["reply_markup"] = keyboard
        plain_params["reply_markup"] = keyboard
    fallback = {
        "method": "sendRichMessage",
        "params": rich_params,
        "fallback": {"method": "sendMessage", "params": plain_params, "fallback": None},
    }
    return {"method": "sendWidget", "params": params, "fallback": fallback}


def widget_edit_entry(chat_id, message_id, screen):
    """Update the state of an existing widget message in place."""
    params = {"chat_id": chat_id, "message_id": message_id, "chat_data": state_json(screen.state)}
    # If the edit fails (old message, deleted widget, fallback message), send a
    # fresh dashboard instead of leaving the tap unanswered.
    fallback = widget_entry(chat_id, screen)
    return {"method": "editMessageWidgetData", "params": params, "fallback": fallback}


def answer_widget_entry(query_id, data=None):
    params = {"widget_query_id": query_id}
    if data is not None:
        params["data"] = data
    return {"method": "answerWidgetQuery", "params": params, "fallback": None}
