"""Server-rendered /login page (no React, no SPA bundle, no injected token).

Providers come from the registry; an OAuth provider renders an anchor to
``/auth/login?provider=<name>``, a ``supports_password`` provider renders a
credential form wired by :data:`_PASSWORD_FORM_SCRIPT`. Styling mirrors the
``@nous-research/ui`` design system; fonts load from the SPA's ``/fonts/``
mount, which the gate allowlists pre-auth.

The ``class="provider-btn"`` anchor is test-stable: the suite extracts its
href to walk the OAuth flow.
"""
from __future__ import annotations

import html
from urllib.parse import quote

from hermes_cli.dashboard_auth import list_session_providers

# Single curly braces are ``str.format`` placeholders; CSS curlies are doubled.
_LOGIN_HTML_TEMPLATE = """\\
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in — Ethos</title>
<style>
@font-face {{font-family:Collapse;font-style:normal;font-weight:400;font-display:swap;src:url('/fonts/Collapse-Regular.woff2') format('woff2')}}
@font-face {{font-family:Collapse;font-style:normal;font-weight:700;font-display:swap;src:url('/fonts/Collapse-Bold.woff2') format('woff2')}}
@font-face {{font-family:Rules;font-style:normal;font-weight:600;font-display:swap;src:url('/fonts/RulesCompressed-Medium.woff2') format('woff2')}}
:root {{--ink:#070b16;--panel:rgba(19,27,48,.7);--line:rgba(179,211,255,.2);--text:#f4f8ff;--muted:#9caec7;--blue:#5ac8fa;--violet:#8b7cff;--cyan:#9ff5ff}}
* {{box-sizing:border-box}} html,body {{margin:0;min-height:100%;background:var(--ink);color:var(--text);font-family:Collapse,system-ui,sans-serif}} body {{min-height:100vh;display:grid;place-items:center;overflow:hidden;padding:2rem;background:radial-gradient(circle at 18% 18%,#192d59 0,transparent 34%),radial-gradient(circle at 85% 78%,#2b1e5b 0,transparent 38%),linear-gradient(135deg,#070b16,#10172b 52%,#080b17)}}
.scene {{position:relative;width:min(100%,980px);min-height:640px;display:grid;place-items:center;perspective:1200px}}
.scene::before {{content:"";position:absolute;inset:8% 7%;border:1px solid rgba(159,245,255,.14);border-radius:32px;transform:rotateX(62deg) rotateZ(-8deg) translateY(23%);box-shadow:0 0 80px rgba(90,200,250,.09),inset 0 0 70px rgba(139,124,255,.06);background:linear-gradient(rgba(159,245,255,.05) 1px,transparent 1px),linear-gradient(90deg,rgba(159,245,255,.05) 1px,transparent 1px);background-size:42px 42px;opacity:.75}}
.scene::after {{content:"";position:absolute;width:55%;height:30%;bottom:3%;left:22%;background:radial-gradient(ellipse,rgba(72,151,255,.27),transparent 68%);filter:blur(24px);transform:rotateX(65deg);pointer-events:none}}
.orb {{position:absolute;border-radius:50%;filter:blur(.2px);pointer-events:none;box-shadow:inset -15px -18px 28px rgba(0,0,0,.35),inset 8px 9px 15px rgba(255,255,255,.45),0 0 50px rgba(90,200,250,.22);animation:float 8s ease-in-out infinite}}
.orb-a {{width:92px;height:92px;top:11%;left:12%;background:radial-gradient(circle at 30% 25%,#d7ffff,#46d6ff 27%,#2161d7 67%,#17134c)}} .orb-b {{width:44px;height:44px;right:15%;top:20%;background:radial-gradient(circle at 30% 25%,#fff,#d09aff 24%,#6844dc 67%,#22114e);animation-delay:-2s}} .orb-c {{width:24px;height:24px;left:20%;bottom:19%;background:radial-gradient(circle at 35% 25%,#fff,#9ff5ff 30%,#1884c9 75%);animation-delay:-4s}}
@keyframes float {{0%,100%{{transform:translate3d(0,0,0)}}50%{{transform:translate3d(0,-16px,18px)}}}}
.card {{position:relative;z-index:2;width:min(100%,430px);padding:2.7rem 2.45rem 2.25rem;border:1px solid var(--line);border-radius:26px;background:linear-gradient(145deg,rgba(40,56,94,.72),rgba(11,17,34,.78));backdrop-filter:blur(24px) saturate(135%);box-shadow:18px 22px 45px rgba(0,0,0,.38),inset 1px 1px 0 rgba(255,255,255,.22),inset -1px -1px 0 rgba(0,0,0,.45);transform:rotateX(2deg) rotateY(-3deg);animation:card-in .75s cubic-bezier(.2,.8,.2,1) both}}
@keyframes card-in {{from{{opacity:0;transform:translateY(24px) rotateX(12deg) rotateY(-10deg) scale(.96)}}to{{opacity:1;transform:rotateX(2deg) rotateY(-3deg)}}}}
.brand {{display:flex;align-items:center;gap:.75rem;margin-bottom:2.4rem;color:var(--text);font:600 1.05rem Rules,sans-serif;letter-spacing:.28em;text-transform:uppercase}} .brand-mark {{width:18px;height:18px;display:inline-block;border-radius:5px;transform:rotate(30deg) skew(-8deg);background:linear-gradient(135deg,var(--cyan),var(--blue) 45%,var(--violet));box-shadow:0 0 22px rgba(90,200,250,.7),inset 2px 2px 4px rgba(255,255,255,.7)}}
h1 {{margin:0 0 .45rem;font:600 2.2rem Rules,sans-serif;letter-spacing:.03em}} .subtitle {{margin:0 0 2rem;color:var(--muted);font-size:.98rem;line-height:1.6}}
.provider-list {{display:grid;gap:.85rem}} .provider-form {{display:grid;gap:.8rem;text-align:left}} .form-title,.field-label {{font-size:.7rem;letter-spacing:.14em;text-transform:uppercase;color:#b8c9e2}} .field {{display:grid;gap:.35rem}} .field-input {{width:100%;padding:.85rem .9rem;border:1px solid rgba(179,211,255,.22);border-radius:12px;background:rgba(3,8,20,.48);color:var(--text);font: .98rem Collapse,sans-serif;outline:none;transition:.2s}} .field-input:focus {{border-color:var(--cyan);box-shadow:0 0 0 3px rgba(90,200,250,.14),0 0 22px rgba(90,200,250,.13)}}
.provider-btn {{display:block;width:100%;padding:.95rem 1rem;border:1px solid rgba(255,255,255,.28);border-radius:13px;text-align:center;text-decoration:none;background:linear-gradient(135deg,#dffbff,#65d9ff 47%,#8e7cff);color:#071022;font-weight:700;letter-spacing:.1em;text-transform:uppercase;cursor:pointer;box-shadow:0 10px 24px rgba(50,135,255,.25),inset 1px 1px 0 rgba(255,255,255,.75);transition:transform .18s,box-shadow .18s}} .provider-btn:hover {{transform:translateY(-3px);box-shadow:0 16px 32px rgba(50,135,255,.38),inset 1px 1px 0 rgba(255,255,255,.75)}} .provider-btn:active {{transform:translateY(0)}} .form-error {{color:#ff9ba9;font-size:.82rem}} .account-link {{margin:1.5rem 0 0;text-align:center;font-size:.88rem}} .account-link a,.footer-link {{color:var(--cyan);text-decoration:none}} .account-link a:hover,.footer-link:hover {{text-decoration:underline}} footer {{margin-top:1.5rem;text-align:center;color:#71829e;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase}}
@media (max-width:600px) {{body{{padding:1rem}}.scene{{min-height:100vh}}.card{{padding:2.1rem 1.35rem 1.8rem;border-radius:21px}}.orb-a{{left:2%;top:8%}}.orb-b{{right:3%;top:16%}}.scene::before{{inset:5% -20%;opacity:.45}}}}
@media (prefers-reduced-motion:reduce) {{*,*::before,*::after{{animation:none!important;transition:none!important}}}}
</style></head><body><main class="scene"><span class="orb orb-a"></span><span class="orb orb-b"></span><span class="orb orb-c"></span><section class="card"><div class="brand"><span class="brand-mark"></span><span>Ethos</span></div><h1>Sign in</h1><p class="subtitle">Enter your credentials to open your private workspace.</p><div class="provider-list">{provider_buttons}</div><p class="account-link"><a href="/register">Create a new account</a></p></section><footer>Secure workspace access · <a class="footer-link" href="/register">Join Ethos</a></footer></main>{password_script}</body></html>
"""

_EMPTY_HTML = """\
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign-in unavailable — Ethos</title>
<style>
  @font-face {
    font-family: 'Collapse';
    font-style: normal;
    font-weight: 400;
    font-display: swap;
    src: url('/fonts/Collapse-Regular.woff2') format('woff2');
  }
  @font-face {
    font-family: 'Rules Compressed';
    font-style: normal;
    font-weight: 600;
    font-display: swap;
    src: url('/fonts/RulesCompressed-Medium.woff2') format('woff2');
  }
  :root {
    --background-base: #0f1117;
    --midground: #f3f4f6;
    --foreground: #ffffff;
    --hairline: color-mix(in srgb, #f3f4f6 16%, transparent);
  }
  *, *::before, *::after { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 0; min-height: 100%;
    background: var(--background-base);
    color: var(--foreground);
    font-family: 'Collapse', system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    font-size: 16px; line-height: 1.5;
    -webkit-font-smoothing: antialiased;
  }
  body {
    display: grid; place-items: center;
    padding: clamp(1.5rem, 6vh, 6rem) 1.25rem;
  }
  main {
    width: 100%; max-width: 32rem;
    padding: 2.25rem 2rem;
    background: color-mix(in srgb, #ffffff 2%, var(--background-base));
    border: 1px solid var(--hairline);
    box-shadow:
      inset 1px 1px 0 0 color-mix(in srgb, #ffffff 5%, transparent),
      inset -1px -1px 0 0 rgba(0, 0, 0, 0.4),
      0 24px 60px -20px rgba(0, 0, 0, 0.6);
  }
  h1 {
    margin: 0 0 1rem;
    font-family: 'Rules Compressed', 'Collapse', sans-serif;
    font-weight: 600; font-size: 1.5rem;
    letter-spacing: 0.05em; text-transform: uppercase;
    color: var(--midground);
  }
  p { margin: 0 0 1rem; }
  code {
    background: var(--midground);
    color: var(--background-base);
    padding: 0.1em 0.35em;
    font-family: 'Courier New', monospace;
    font-size: 0.9em;
  }
  a { color: var(--midground); }
</style>
</head>
<body>
<main>
<h1>Sign-in unavailable</h1>
<p>This Ethos workspace is bound to a non-loopback host but no authentication
providers are available.</p>
<p>Configure the bundled username/password provider or an OAuth provider.
See the <a href="https://hermes-agent.nousresearch.com/docs/user-guide/features/web-dashboard#authentication-gated-mode">dashboard
authentication documentation</a> for setup instructions.</p>
<p>For auth-free local use, bind to <code>127.0.0.1</code> and connect through
an SSH tunnel or Tailscale.</p>
</main>
</body>
</html>
"""


# Emitted ONLY when a ``supports_password`` provider is listed, so OAuth-only
# login pages stay script-free. Plain string (not ``str.format``): braces are
# literal. One delegated submit handler covers every form; the provider name
# comes from the form's ``data-provider`` attribute.
_PASSWORD_FORM_SCRIPT = """\
<script>
(function () {
  function handle(form) {
    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      var err = form.querySelector('.form-error');
      var btn = form.querySelector('button[type=submit]');
      if (err) { err.hidden = true; err.textContent = ''; }
      if (btn) { btn.disabled = true; }
      var body = {
        provider: form.getAttribute('data-provider') || '',
        username: (form.querySelector('input[name=username]') || {}).value || '',
        password: (form.querySelector('input[name=password]') || {}).value || '',
        next: (form.querySelector('input[name=next]') || {}).value || ''
      };
      fetch('/auth/password-login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        credentials: 'same-origin'
      }).then(function (resp) {
        if (resp.ok) {
          return resp.json().then(function (data) {
            window.location.assign((data && data.next) || '/');
          });
        }
        var msg = resp.status === 429
          ? 'Too many attempts. Please wait and try again.'
          : (resp.status === 401 ? 'Invalid username or password.'
                                 : 'Sign-in failed. Please try again.');
        if (err) { err.textContent = msg; err.hidden = false; }
        if (btn) { btn.disabled = false; }
      }).catch(function () {
        if (err) { err.textContent = 'Network error. Please try again.'; err.hidden = false; }
        if (btn) { btn.disabled = false; }
      });
    });
  }
  var forms = document.querySelectorAll('form.provider-form');
  for (var i = 0; i < forms.length; i++) { handle(forms[i]); }
})();
</script>
"""


def render_login_html(*, next_path: str = "") -> str:
    """Return the full HTML for ``GET /login``.

    ``next_path`` is threaded into each provider button/form so the OAuth round
    trip carries it end-to-end. The caller validates it same-origin; it is
    HTML-escaped here as defence in depth.
    """
    providers = list_session_providers()
    if not providers:
        return _EMPTY_HTML
    # URL-encode then HTML-escape, matching the gate's ``_safe_next_target``
    # shape so a round-tripped value is byte-identical.
    next_qs = f"&next={html.escape(quote(next_path, safe=''), quote=True)}" if next_path else ""
    buttons = [
        _render_password_form(p, next_path) if getattr(p, "supports_password", False) else
        f'      <a class="provider-btn" '
        f'href="/auth/login?provider={html.escape(p.name, quote=True)}{next_qs}">'
        f'Sign in with {html.escape(p.display_name)}</a>'
        for p in providers
    ]
    needs_password_script = any(getattr(p, "supports_password", False) for p in providers)
    return _LOGIN_HTML_TEMPLATE.format(
        provider_buttons="\n".join(buttons),
        password_script=_PASSWORD_FORM_SCRIPT if needs_password_script else "",
    )


def _render_password_form(provider, next_path: str) -> str:
    """Username/password form for a ``supports_password`` provider.

    ``next_path`` rides in a hidden field (already validated by the caller,
    HTML-escaped here). The provider name is a ``data-`` attribute so the
    script does not depend on field ordering.
    """
    pname = html.escape(provider.name, quote=True)
    plabel = html.escape(provider.display_name)
    safe_next = html.escape(next_path, quote=True) if next_path else ""
    return (
        f'      <form class="provider-form" data-provider="{pname}" '
        f'autocomplete="on">\n'
        f'        <div class="form-title">Sign in with {plabel}</div>\n'
        f'        <input type="hidden" name="next" value="{safe_next}">\n'
        f'        <label class="field">\n'
        f'          <span class="field-label">Username or email</span>\n'
        f'          <input class="field-input" type="text" name="username" '
        f'autocomplete="username" autocapitalize="none" '
        f'autocorrect="off" spellcheck="false" required>\n'
        f'        </label>\n'
        f'        <label class="field">\n'
        f'          <span class="field-label">Password</span>\n'
        f'          <input class="field-input" type="password" name="password" '
        f'autocomplete="current-password" required>\n'
        f'        </label>\n'
        f'        <div class="form-error" role="alert" hidden></div>\n'
        f'        <button class="provider-btn" type="submit">Sign in</button>\n'
        f'      </form>'
    )


def render_register_html() -> str:
    """Return the local registration page using the Ethos 3-D auth experience."""
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Create account — Ethos</title>
<style>
@font-face{font-family:Collapse;src:url('/fonts/Collapse-Regular.woff2') format('woff2')}@font-face{font-family:Rules;src:url('/fonts/RulesCompressed-Medium.woff2') format('woff2')}
:root{--ink:#070b16;--text:#f4f8ff;--muted:#9caec7;--cyan:#9ff5ff;--blue:#5ac8fa;--violet:#8b7cff;--line:rgba(179,211,255,.2)}*{box-sizing:border-box}html,body{margin:0;min-height:100%;background:var(--ink);color:var(--text);font-family:Collapse,system-ui,sans-serif}body{min-height:100vh;display:grid;place-items:center;overflow:hidden;padding:1.5rem;background:radial-gradient(circle at 18% 18%,#192d59 0,transparent 34%),radial-gradient(circle at 85% 78%,#2b1e5b 0,transparent 38%),linear-gradient(135deg,#070b16,#10172b 52%,#080b17)}.scene{position:relative;width:min(100%,980px);min-height:640px;display:grid;place-items:center;perspective:1200px}.scene:before{content:"";position:absolute;inset:8% 7%;border:1px solid rgba(159,245,255,.14);border-radius:32px;transform:rotateX(62deg) rotateZ(-8deg) translateY(23%);box-shadow:0 0 80px rgba(90,200,250,.09),inset 0 0 70px rgba(139,124,255,.06);background:linear-gradient(rgba(159,245,255,.05) 1px,transparent 1px),linear-gradient(90deg,rgba(159,245,255,.05) 1px,transparent 1px);background-size:42px 42px}.orb{position:absolute;border-radius:50%;box-shadow:inset -15px -18px 28px #0006,inset 8px 9px 15px #ffffff73,0 0 50px #5ac8fa38;animation:float 8s ease-in-out infinite}.orb-a{width:82px;height:82px;top:12%;left:12%;background:radial-gradient(circle at 30% 25%,#d7ffff,#46d6ff 27%,#2161d7 67%,#17134c)}.orb-b{width:38px;height:38px;right:15%;top:20%;background:radial-gradient(circle at 30% 25%,#fff,#d09aff 24%,#6844dc 67%,#22114e);animation-delay:-2s}@keyframes float{0%,100%{transform:translate3d(0,0,0)}50%{transform:translate3d(0,-16px,18px)}}.card{position:relative;z-index:2;width:min(100%,455px);padding:2.5rem 2.25rem 2rem;border:1px solid var(--line);border-radius:26px;background:linear-gradient(145deg,#28385eba,#0b1122c7);backdrop-filter:blur(24px) saturate(135%);box-shadow:18px 22px 45px #0006,inset 1px 1px #ffffff38,inset -1px -1px #0007;transform:rotateX(2deg) rotateY(-3deg);animation:card-in .75s cubic-bezier(.2,.8,.2,1) both}@keyframes card-in{from{opacity:0;transform:translateY(24px) rotateX(12deg) rotateY(-10deg) scale(.96)}to{opacity:1;transform:rotateX(2deg) rotateY(-3deg)}}.brand{display:flex;align-items:center;gap:.75rem;margin-bottom:2.2rem;color:var(--text);font:600 1.05rem Rules,sans-serif;letter-spacing:.28em;text-transform:uppercase}.brand-mark{width:18px;height:18px;display:inline-block;border-radius:5px;transform:rotate(30deg) skew(-8deg);background:linear-gradient(135deg,var(--cyan),var(--blue) 45%,var(--violet));box-shadow:0 0 22px #5ac8fab3,inset 2px 2px 4px #ffffffb3}h1{margin:0 0 .45rem;font:600 2.1rem Rules,sans-serif;letter-spacing:.03em}.subtitle{margin:0 0 1.8rem;color:var(--muted);font-size:.96rem;line-height:1.6}.form{display:grid;gap:.85rem}.field{display:grid;gap:.35rem}.label{font-size:.7rem;letter-spacing:.14em;text-transform:uppercase;color:#b8c9e2}.input{width:100%;padding:.82rem .9rem;border:1px solid #b3d3ff38;border-radius:12px;background:#0308147a;color:var(--text);font:.98rem Collapse,sans-serif;outline:none}.input:focus{border-color:var(--cyan);box-shadow:0 0 0 3px #5ac8fa24,0 0 22px #5ac8fa21}.button{padding:.95rem 1rem;border:1px solid #ffffff47;border-radius:13px;background:linear-gradient(135deg,#dffbff,#65d9ff 47%,#8e7cff);color:#071022;font-weight:700;letter-spacing:.1em;text-transform:uppercase;cursor:pointer;box-shadow:0 10px 24px #3287ff40,inset 1px 1px #ffffffbf;transition:transform .18s}.button:hover{transform:translateY(-3px)}.button:disabled{opacity:.55}.error{color:#ff9ba9;font-size:.82rem}.links{text-align:center;margin-top:1.35rem;font-size:.88rem}.links a{color:var(--cyan);text-decoration:none}.links a:hover{text-decoration:underline}footer{margin-top:1.5rem;text-align:center;color:#71829e;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase}@media(max-width:600px){.scene{min-height:100vh}.card{padding:2rem 1.25rem 1.7rem}.orb-a{left:1%;top:8%}.orb-b{right:1%;top:16%}}@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
</style></head><body><main class="scene"><span class="orb orb-a"></span><span class="orb orb-b"></span><section class="card"><div class="brand"><span class="brand-mark"></span><span>Ethos</span></div><h1>Create account</h1><p class="subtitle">Build your private workspace in a few seconds.</p><form class="form" id="register-form"><label class="field"><span class="label">Username</span><input class="input" name="username" minlength="3" maxlength="64" pattern="[A-Za-z0-9_-]+" required autocomplete="username"></label><label class="field"><span class="label">Email</span><input class="input" type="email" name="email" required autocomplete="email"></label><label class="field"><span class="label">Password</span><input class="input" type="password" name="password" minlength="8" required autocomplete="new-password"></label><div class="error" id="error" role="alert" hidden></div><button class="button" type="submit">Create account</button></form><div class="links"><a href="/login">Already have an account? Sign in</a></div></section><footer>Private by design · Ethos workspace</footer></main><script>(function(){var f=document.getElementById('register-form'),e=document.getElementById('error'),b=f.querySelector('button');f.addEventListener('submit',function(ev){ev.preventDefault();e.hidden=true;b.disabled=true;var d=new FormData(f);fetch('/auth/register',{method:'POST',headers:{'Content-Type':'application/json'},credentials:'same-origin',body:JSON.stringify({provider:'basic',username:d.get('username'),email:d.get('email'),password:d.get('password')})}).then(function(r){return r.json().then(function(x){if(!r.ok)throw new Error(x.detail||'Registration failed');location.assign('/login')})}).catch(function(x){e.textContent=x.message==='account already exists'?'Username or email already exists.':x.message;e.hidden=false;b.disabled=false})})})();</script></body></html>"""
