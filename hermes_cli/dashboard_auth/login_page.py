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
:root{{color-scheme:light;--paper:#f6f7f9;--paper-deep:#e8ebef;--ink:#16191f;--ink-soft:#4b5563;--muted:#6b7280;--line:rgba(17,24,39,.14);--line-strong:rgba(17,24,39,.24);--button:#16191f;--button-hover:#303641;--button-ink:#ffffff;--danger:#b42318}}
*{{box-sizing:border-box}}html,body{{margin:0;min-height:100%;background:var(--paper);color:var(--ink);font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}}body{{min-height:100vh}}.scene{{position:relative;isolation:isolate;display:grid;place-items:center;min-height:100vh;overflow:hidden;padding:2rem 1rem;background:radial-gradient(circle at 12% 18%,#fff 0,rgba(255,255,255,.72) 17%,transparent 38%),radial-gradient(circle at 88% 82%,#dfe3e8 0,rgba(223,227,232,.55) 18%,transparent 43%),linear-gradient(135deg,#fafafa 0%,var(--paper) 49%,var(--paper-deep) 100%)}}.scene:before{{content:"";position:absolute;inset:46% -8% -18%;z-index:-1;opacity:.48;transform:perspective(650px) rotateX(58deg);transform-origin:top center;background-image:linear-gradient(rgba(31,41,55,.12) 1px,transparent 1px),linear-gradient(90deg,rgba(31,41,55,.12) 1px,transparent 1px);background-size:46px 46px;mask-image:linear-gradient(to bottom,transparent,#000 18%,#000)}}.scene:after{{content:"";position:absolute;inset:0;z-index:-2;pointer-events:none;opacity:.25;background-image:radial-gradient(rgba(17,24,39,.22) .5px,transparent .6px);background-size:5px 5px;mix-blend-mode:multiply}}.orb{{position:absolute;border-radius:50%;pointer-events:none;filter:grayscale(1);box-shadow:inset -18px -20px 32px rgba(17,24,39,.24),inset 9px 9px 18px rgba(255,255,255,.95),0 18px 42px rgba(31,41,55,.17);animation:float 9s ease-in-out infinite}}.orb-a{{width:92px;height:92px;top:11%;left:12%;background:radial-gradient(circle at 29% 24%,#fff,#f3f4f6 22%,#cbd5e1 58%,#6b7280 88%)}}.orb-b{{width:46px;height:46px;right:15%;top:20%;background:radial-gradient(circle at 30% 25%,#fff,#f3f4f6 25%,#9ca3af 63%,#4b5563 90%);animation-delay:-2.5s}}.orb-c{{width:29px;height:29px;bottom:21%;left:21%;background:radial-gradient(circle at 30% 25%,#fff,#e5e7eb 55%,#6b7280);animation-delay:-5s}}@keyframes float{{0%,100%{{transform:translate3d(0,0,0)}}50%{{transform:translate3d(0,-16px,15px)}}}}.card{{position:relative;z-index:2;width:min(100%,460px);padding:2.65rem 2.35rem 2.1rem;border:1px solid rgba(255,255,255,.95);border-radius:24px;background:linear-gradient(145deg,rgba(255,255,255,.9),rgba(235,238,242,.84));backdrop-filter:blur(24px) saturate(115%);box-shadow:0 28px 70px rgba(31,41,55,.18),0 8px 20px rgba(31,41,55,.08),inset 1px 1px #fff,inset -1px -1px rgba(107,114,128,.18);transform:rotateX(2deg) rotateY(-2deg);animation:card-in .75s cubic-bezier(.2,.8,.2,1) both}}@keyframes card-in{{from{{opacity:0;transform:translateY(24px) rotateX(10deg) rotateY(-8deg) scale(.97)}}to{{opacity:1;transform:rotateX(2deg) rotateY(-2deg)}}}}.brand{{display:flex;align-items:center;gap:.75rem;margin-bottom:2.25rem;color:var(--ink);font-size:1.02rem;font-weight:750;letter-spacing:.27em;text-transform:uppercase}}.brand-mark{{width:19px;height:19px;display:inline-block;border-radius:5px;transform:rotate(30deg) skew(-8deg);background:linear-gradient(135deg,#111827,#4b5563 52%,#d1d5db);box-shadow:0 5px 12px rgba(17,24,39,.2),inset 2px 2px 4px rgba(255,255,255,.75)}}h1{{margin:0 0 .45rem;font-size:2.15rem;font-weight:750;letter-spacing:-.035em}}.subtitle{{margin:0 0 1.8rem;color:var(--ink-soft);font-size:.96rem;line-height:1.6}}.form{{display:grid;gap:.9rem}}.field{{display:grid;gap:.38rem}}.label{{font-size:.7rem;letter-spacing:.14em;text-transform:uppercase;color:#374151;font-weight:700}}.input{{width:100%;padding:.88rem .95rem;border:1px solid var(--line-strong);border-radius:12px;background:rgba(255,255,255,.72);color:var(--ink);font:.98rem ui-sans-serif,system-ui,sans-serif;outline:none;transition:border-color .2s,box-shadow .2s,background .2s,transform .2s}}.input:hover{{background:#fff;border-color:rgba(17,24,39,.35)}}.input:focus{{border-color:#111827;background:#fff;box-shadow:0 0 0 4px rgba(17,24,39,.1),0 8px 18px rgba(17,24,39,.08);transform:translateY(-1px)}}.button{{position:relative;overflow:hidden;display:flex;align-items:center;justify-content:center;min-height:52px;padding:1rem 1.15rem;border:1px solid #111827;border-radius:12px;background:linear-gradient(135deg,#111827 0%,#252b35 52%,#4b5563 100%);color:var(--button-ink);font-size:.78rem;font-weight:800;letter-spacing:.13em;text-transform:uppercase;cursor:pointer;box-shadow:0 12px 22px rgba(17,24,39,.22),0 3px 0 rgba(17,24,39,.25),inset 1px 1px rgba(255,255,255,.22);transition:transform .2s,box-shadow .2s,filter .2s}}.button:before{{content:"";position:absolute;inset:0;transform:translateX(-110%);background:linear-gradient(105deg,transparent 25%,rgba(255,255,255,.24) 48%,transparent 70%);transition:transform .55s ease}}.button:hover{{transform:translateY(-3px);filter:brightness(1.12);box-shadow:0 17px 28px rgba(17,24,39,.25),0 3px 0 rgba(17,24,39,.25),inset 1px 1px rgba(255,255,255,.25)}}.button:hover:before{{transform:translateX(110%)}}.button:active{{transform:translateY(0);box-shadow:0 7px 13px rgba(17,24,39,.2),inset 1px 1px rgba(255,255,255,.18)}}.button:focus-visible{{outline:3px solid rgba(17,24,39,.22);outline-offset:3px}}.button:disabled{{opacity:.55;cursor:wait;transform:none}}.error{{color:var(--danger);font-size:.82rem;font-weight:600}}.links{{text-align:center;margin-top:1.4rem;font-size:.88rem}}.links a{{color:#1f2937;text-decoration:none;border-bottom:1px solid rgba(31,41,55,.3);transition:color .2s,border-color .2s}}.links a:hover{{color:#000;border-color:#000}}footer{{margin-top:1.5rem;text-align:center;color:#6b7280;font-size:.72rem;letter-spacing:.12em;text-transform:uppercase}}@media(max-width:600px){{.scene{{min-height:100vh;padding:1rem}}.card{{padding:2.1rem 1.25rem 1.75rem}}.orb-a{{left:1%;top:8%}}.orb-b{{right:1%;top:16%}}.orb-c{{left:8%;bottom:13%}}}}@media(prefers-reduced-motion:reduce){{*,*::before,*::after{{animation:none!important;transition:none!important}}}}
.provider-list{{display:grid;gap:.9rem}}.provider-form{{display:grid;gap:.9rem}}.form-title{{margin:0 0 .05rem;color:#374151;font-size:.76rem;font-weight:750;letter-spacing:.08em;text-transform:uppercase}}.provider-form .field{{display:grid;gap:.38rem}}.field-label{{font-size:.7rem;letter-spacing:.14em;text-transform:uppercase;color:#374151;font-weight:700}}.field-input{{width:100%;padding:.88rem .95rem;border:1px solid rgba(17,24,39,.24);border-radius:12px;background:rgba(255,255,255,.72);color:#16191f;font:.98rem ui-sans-serif,system-ui,sans-serif;outline:none;transition:border-color .2s,box-shadow .2s,background .2s,transform .2s}}.field-input:hover{{background:#fff;border-color:rgba(17,24,39,.35)}}.field-input:focus{{border-color:#111827;background:#fff;box-shadow:0 0 0 4px rgba(17,24,39,.1),0 8px 18px rgba(17,24,39,.08);transform:translateY(-1px)}}.provider-btn{{position:relative;overflow:hidden;display:flex;align-items:center;justify-content:center;width:100%;min-height:52px;padding:1rem 1.15rem;border:1px solid #111827;border-radius:12px;background:linear-gradient(135deg,#111827 0%,#252b35 52%,#4b5563 100%);color:#fff;font-size:.78rem;font-weight:800;letter-spacing:.13em;text-transform:uppercase;text-decoration:none;cursor:pointer;box-shadow:0 12px 22px rgba(17,24,39,.22),0 3px 0 rgba(17,24,39,.25),inset 1px 1px rgba(255,255,255,.22);transition:transform .2s,box-shadow .2s,filter .2s}}.provider-btn:before{{content:"";position:absolute;inset:0;transform:translateX(-110%);background:linear-gradient(105deg,transparent 25%,rgba(255,255,255,.24) 48%,transparent 70%);transition:transform .55s ease}}.provider-btn:hover{{transform:translateY(-3px);filter:brightness(1.12);box-shadow:0 17px 28px rgba(17,24,39,.25),0 3px 0 rgba(17,24,39,.25),inset 1px 1px rgba(255,255,255,.25)}}.provider-btn:hover:before{{transform:translateX(110%)}}.provider-btn:active{{transform:translateY(0)}}.provider-btn:focus-visible{{outline:3px solid rgba(17,24,39,.22);outline-offset:3px}}.form-error{{color:#b42318;font-size:.82rem;font-weight:600}}.account-link{{text-align:center;margin:1.4rem 0 0;font-size:.88rem}}.account-link a,.footer-link{{color:#1f2937;text-decoration:none;border-bottom:1px solid rgba(31,41,55,.3);transition:color .2s,border-color .2s}}.account-link a:hover,.footer-link:hover{{color:#000;border-color:#000}}.provider-list{{display:grid;gap:.9rem}}.provider-form{{display:grid;gap:.9rem}}.form-title{{margin:0 0 .05rem;color:#374151;font-size:.76rem;font-weight:750;letter-spacing:.08em;text-transform:uppercase}}.provider-form .field{{display:grid;gap:.38rem}}.field-label{{font-size:.7rem;letter-spacing:.14em;text-transform:uppercase;color:#374151;font-weight:700}}.field-input{{width:100%;padding:.88rem .95rem;border:1px solid rgba(17,24,39,.24);border-radius:12px;background:rgba(255,255,255,.72);color:#16191f;font:.98rem ui-sans-serif,system-ui,sans-serif;outline:none;transition:border-color .2s,box-shadow .2s,background .2s,transform .2s}}.field-input:hover{{background:#fff;border-color:rgba(17,24,39,.35)}}.field-input:focus{{border-color:#111827;background:#fff;box-shadow:0 0 0 4px rgba(17,24,39,.1),0 8px 18px rgba(17,24,39,.08);transform:translateY(-1px)}}.provider-btn{{position:relative;overflow:hidden;display:flex;align-items:center;justify-content:center;width:100%;min-height:52px;padding:1rem 1.15rem;border:1px solid #111827;border-radius:12px;background:linear-gradient(135deg,#111827 0%,#252b35 52%,#4b5563 100%);color:#fff;font-size:.78rem;font-weight:800;letter-spacing:.13em;text-transform:uppercase;text-decoration:none;cursor:pointer;box-shadow:0 12px 22px rgba(17,24,39,.22),0 3px 0 rgba(17,24,39,.25),inset 1px 1px rgba(255,255,255,.22);transition:transform .2s,box-shadow .2s,filter .2s}}.provider-btn:before{{content:"";position:absolute;inset:0;transform:translateX(-110%);background:linear-gradient(105deg,transparent 25%,rgba(255,255,255,.24) 48%,transparent 70%);transition:transform .55s ease}}.provider-btn:hover{{transform:translateY(-3px);filter:brightness(1.12);box-shadow:0 17px 28px rgba(17,24,39,.25),0 3px 0 rgba(17,24,39,.25),inset 1px 1px rgba(255,255,255,.25)}}.provider-btn:hover:before{{transform:translateX(110%)}}.provider-btn:active{{transform:translateY(0)}}.provider-btn:focus-visible{{outline:3px solid rgba(17,24,39,.22);outline-offset:3px}}.form-error{{color:#b42318;font-size:.82rem;font-weight:600}}.account-link{{text-align:center;margin:1.4rem 0 0;font-size:.88rem}}.account-link a,.footer-link{{color:#1f2937;text-decoration:none;border-bottom:1px solid rgba(31,41,55,.3);transition:color .2s,border-color .2s}}.account-link a:hover,.footer-link:hover{{color:#000;border-color:#000}}</style></head><body><main class="scene"><span class="orb orb-a"></span><span class="orb orb-b"></span><span class="orb orb-c"></span><span class="orb orb-c"></span><span class="orb orb-c"></span><section class="card"><div class="brand"><span class="brand-mark"></span><span>Ethos</span></div><h1>Sign in</h1><p class="subtitle">Enter your credentials to open your private workspace.</p><div class="provider-list">{provider_buttons}</div><p class="account-link"><a href="/register">Create a new account</a></p></section><footer>Secure workspace access · <a class="footer-link" href="/register">Join Ethos</a></footer></main>{password_script}</body></html>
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
</style></head><body><main class="scene"><span class="orb orb-a"></span><span class="orb orb-b"></span><span class="orb orb-c"></span><span class="orb orb-c"></span><section class="card"><div class="brand"><span class="brand-mark"></span><span>Ethos</span></div><h1>Create account</h1><p class="subtitle">Build your private workspace in a few seconds.</p><form class="form" id="register-form"><label class="field"><span class="label">Username</span><input class="input" name="username" minlength="3" maxlength="64" pattern="[A-Za-z0-9_-]+" required autocomplete="username"></label><label class="field"><span class="label">Email</span><input class="input" type="email" name="email" required autocomplete="email"></label><label class="field"><span class="label">Password</span><input class="input" type="password" name="password" minlength="8" required autocomplete="new-password"></label><div class="error" id="error" role="alert" hidden></div><button class="button" type="submit">Create account</button></form><div class="links"><a href="/login">Already have an account? Sign in</a></div></section><footer>Private by design · Ethos workspace</footer></main><script>(function(){var f=document.getElementById('register-form'),e=document.getElementById('error'),b=f.querySelector('button');f.addEventListener('submit',function(ev){ev.preventDefault();e.hidden=true;b.disabled=true;var d=new FormData(f);fetch('/auth/register',{method:'POST',headers:{'Content-Type':'application/json'},credentials:'same-origin',body:JSON.stringify({provider:'basic',username:d.get('username'),email:d.get('email'),password:d.get('password')})}).then(function(r){return r.json().then(function(x){if(!r.ok)throw new Error(x.detail||'Registration failed');location.assign('/login')})}).catch(function(x){e.textContent=x.message==='account already exists'?'Username or email already exists.':x.message;e.hidden=false;b.disabled=false})})})();</script></body></html>"""
