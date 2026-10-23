"""Server-rendered, mobile-first authentication pages for the dashboard."""
from __future__ import annotations

import base64
import html
from pathlib import Path
from urllib.parse import quote

from ethos_cli.dashboard_auth import list_session_providers


def _logo_src() -> str:
    """Inline the logo so the pre-auth page does not depend on a gated asset route."""
    for path in (Path(__file__).parents[2] / "ethos_cli" / "web_dist" / "ethos-logo.png",
                 Path(__file__).parents[2] / "web" / "public" / "ethos-logo.png"):
        try:
            return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
        except OSError:
            continue
    return "/ethos-logo.png"


_LOGO_SRC = _logo_src()

_BASE_CSS = r"""
:root{color-scheme:light;--ink:#171717;--copy:#737373;--line:#e8e8e8;--soft:#fafafa;--blue:#2563eb;--danger:#b42318}
*{box-sizing:border-box}html,body{margin:0;min-height:100%;background:#fafafa;color:var(--ink);font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}body{min-height:100vh}
.auth-page{min-height:100vh;padding:28px 20px 40px}.topbar{width:min(100%,760px);margin:0 auto;display:flex;align-items:center}.brand{display:inline-flex;align-items:center;gap:10px;color:#171717;text-decoration:none;font-size:24px;font-weight:700;letter-spacing:-.04em}.brand img{width:34px;height:34px;object-fit:contain;border-radius:8px}.auth-content{width:min(100%,630px);margin:clamp(42px,7vh,82px) auto 0;text-align:center}.hero-mark{width:56px;height:56px;object-fit:contain;margin:0 auto 20px;border-radius:18px}.auth-content h1{margin:0;font-size:clamp(28px,5vw,40px);line-height:1.08;letter-spacing:-.055em;font-weight:500}.subtitle{margin:10px 0 28px;color:var(--copy);font-size:clamp(15px,2.5vw,18px);line-height:1.45;font-weight:400}.provider-list{display:grid;gap:10px}.provider-btn{position:relative;display:flex;align-items:center;justify-content:center;gap:12px;width:100%;min-height:68px;padding:15px 24px;border:1px solid #ededed;border-radius:14px;color:#171717;background:#fff;box-shadow:0 2px 5px rgba(0,0,0,.025);font:inherit;font-size:18px;font-weight:450;text-decoration:none;cursor:pointer;transition:border-color .16s,box-shadow .16s,transform .16s}.provider-btn:hover{border-color:#d4d4d4;box-shadow:0 5px 16px rgba(0,0,0,.07);transform:translateY(-1px)}.provider-btn:focus-visible,.input:focus-visible,.button:focus-visible{outline:3px solid #bfdbfe;outline-offset:2px}.provider-icon{position:absolute;left:25px;display:grid;place-items:center;width:25px;height:25px;color:#171717}.provider-icon svg{width:24px;height:24px}.provider-btn-disabled{color:#404040}.provider-btn-disabled:hover{background:#fff}.provider-soon{display:none}.divider{display:flex;align-items:center;gap:16px;margin:30px 0 27px;color:#858585;font-size:17px;font-weight:400}.divider:before,.divider:after{content:"";height:1px;flex:1;background:#e6e6e6}.provider-form{display:grid;gap:14px}.form-title{display:none}.field{display:block}.field-label{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)}.field-input,.input{width:100%;min-height:68px;padding:15px 22px;border:1px solid transparent;border-radius:14px;color:#171717;background:#fff;font:inherit;font-size:18px;outline:none;box-shadow:0 2px 5px rgba(0,0,0,.025)}.field-input::placeholder,.input::placeholder{color:#a3a3a3}.field-input:focus,.input:focus{border-color:#93c5fd;box-shadow:0 0 0 4px #dbeafe}.provider-form .field:nth-of-type(3){display:none}.button{width:100%;min-height:68px;border:0;border-radius:14px;color:#fff;background:#9a9a9a;font:inherit;font-size:18px;font-weight:500;cursor:pointer;transition:background .16s}.button:hover{background:#707070}.button:disabled{opacity:.55;cursor:wait}.form-error,.error{margin-top:3px;color:var(--danger);font-size:14px;line-height:1.45}.auth-notice{margin:17px 0 0;padding:13px;border:1px solid #bfdbfe;border-radius:12px;color:#1e40af;background:#eff6ff;font-size:14px;line-height:1.5}.passkey-btn{margin-top:14px}.passkey-btn .provider-icon{left:25px}.support{margin:34px 0 0;color:#737373;font-size:16px}.support a{color:#606060;text-decoration:underline;text-underline-offset:3px}.security-note{margin:14px 0 0;color:#a3a3a3;font-size:12px}.account-link{margin:28px 0 0;color:#737373;font-size:15px}.account-link a{color:#404040;font-weight:600;text-decoration:underline;text-underline-offset:3px}
@media(max-width:560px){.auth-page{padding:24px 16px 35px}.brand{font-size:22px} .auth-content{margin-top:44px} .hero-mark{width:52px;height:52px;margin-bottom:18px} .auth-content h1{font-size:30px} .subtitle{margin:10px 0 25px;font-size:16px} .provider-btn,.field-input,.input,.button{min-height:52px;font-size:15px}.provider-btn{padding-left:52px;padding-right:18px}.provider-icon{left:21px} .divider{margin:22px 0 19px}.support{margin-top:30px;font-size:15px}}
"""

_LOGIN_TEMPLATE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="theme-color" content="#fafafa"><link rel="icon" type="image/png" href="/ethos-logo.png"><title>Sign in — Ethos</title><style>%s</style></head><body><main class="auth-page"><header class="topbar"><a class="brand" href="/login"><img src="/ethos-logo.png" alt="Ethos logo"><span>Ethos</span></a></header><section class="auth-content"><img class="hero-mark" src="/ethos-logo.png" alt=""><h1>Sign in or sign up</h1><p class="subtitle">Start creating with Ethos</p><div class="provider-list">%s</div><div class="auth-notice" id="auth-notice" role="status" hidden></div><div class="support">Can't find your sign-in method? <a href="mailto:support@example.com">Contact support</a></div><div class="security-note">Secure sign-in · Your credentials stay private</div><p class="account-link">Don't have an account? <a href="/register">Sign up</a></p></section></main>%s</body></html>"""

_EMPTY_HTML = ("""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Sign-in unavailable — Ethos</title><style>%s body{display:grid;place-items:center;padding:24px}.empty{text-align:center}.empty img{width:64px}.empty p{color:#737373}</style></head><body><section class="empty"><img src="/ethos-logo.png" alt="Ethos logo"><h1>Sign-in is not configured</h1><p>Configure an authentication provider, then reload this page.</p></section></body></html>""" % _BASE_CSS).replace("/ethos-logo.png", _LOGO_SRC)

_PASSWORD_FORM_SCRIPT = r"""
<script>
(function(){
  document.querySelectorAll('form.provider-form').forEach(function(form){
    form.addEventListener('submit',function(ev){
      ev.preventDefault();
      var err=form.querySelector('.form-error'),btn=form.querySelector('button[type=submit]');
      if(err){err.hidden=true;err.textContent='';} if(btn){btn.disabled=true;}
      var body={provider:form.getAttribute('data-provider')||'',username:(form.querySelector('input[name=username]')||{}).value||'',password:(form.querySelector('input[name=password]')||{}).value||'',next:(form.querySelector('input[name=next]')||{}).value||''};
      fetch('/auth/password-login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),credentials:'same-origin'}).then(function(resp){
        if(resp.ok)return resp.json().then(function(data){window.location.assign((data&&data.next)||'/');});
        var msg=resp.status===429?'Too many attempts. Please wait and try again.':(resp.status===401?'Invalid username or password.':'Sign-in failed. Please try again.');
        if(err){err.textContent=msg;err.hidden=false;}if(btn){btn.disabled=false;}
      }).catch(function(){if(err){err.textContent='Network error. Please try again.';err.hidden=false;}if(btn){btn.disabled=false;}});
    });
  });
}());
</script>
"""


def _provider_icon(provider) -> str:
    key=f"{provider.name} {provider.display_name}".lower()
    if "google" in key:
        path='<path d="M21.8 10.2h-9.7v3.8h5.6c-.6 2.4-2.8 4-5.6 4a6.1 6.1 0 1 1 4.2-10.5l2.8-2.7A10 10 0 1 0 12 22c5.5 0 9.2-3.9 9.2-9.6 0-.7-.1-1.5-.2-2.2Z" fill="#4285F4"/><path d="M12.1 10.2h9.7c.1.7.2 1.5.2 2.2 0 1.3-.2 2.5-.6 3.6l-4-3.1h-5.3Z" fill="#34A853"/><path d="M12.1 10.2V6.4h4.4l2.8 2.7-2.6 2.1Z" fill="#FBBC05"/><path d="M12.1 10.2H7.7a6.1 6.1 0 0 0 4.4 5.8v3.8A10 10 0 0 1 2 12h10.1Z" fill="#EA4335"/>'
    elif "microsoft" in key:
        path='<path d="M3 3h8.5v8.5H3z" fill="#f25022"/><path d="M12.5 3H21v8.5h-8.5z" fill="#7fba00"/><path d="M3 12.5h8.5V21H3z" fill="#00a4ef"/><path d="M12.5 12.5H21V21h-8.5z" fill="#ffb900"/>'
    elif "apple" in key:
        path='<path d="M16.6 12.6c0-1.8 1.5-2.7 1.6-2.8-.9-1.3-2.3-1.5-2.8-1.5-1.2-.1-2.3.7-2.9.7-.6 0-1.5-.7-2.5-.7-1.3 0-2.5.8-3.2 1.9-1.4 2.4-.4 6 1 8 .7 1 1.5 2.1 2.6 2.1 1 0 1.4-.7 2.6-.7 1.2 0 1.5.7 2.6.7 1.1 0 1.8-1 2.5-2 .8-1.1 1.1-2.2 1.1-2.3-.1 0-2-.8-2-3.4Zm-1.9-5.1c.5-.6.8-1.4.7-2.2-.7 0-1.6.5-2.1 1.1-.5.5-.9 1.4-.8 2.1.8.1 1.6-.4 2.2-1Z" fill="currentColor"/>'
    elif "facebook" in key:
        path='<path d="M13.5 21v-8h2.7l.4-3h-3.1V8.1c0-.9.3-1.5 1.6-1.5h1.7V4a22 22 0 0 0-2.4-.1c-2.4 0-4 1.5-4 4.1V10H8v3h2.3v8h3.2Z" fill="#1877F2"/>'
    elif "github" in key:
        path='<path d="M12 2a10 10 0 0 0-3.2 19.5c.5.1.7-.2.7-.5v-1.8c-2.8.6-3.4-1.2-3.4-1.2-.5-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 0 1.5 1 1.5 1 .9 1.5 2.3 1.1 2.9.8.1-.7.4-1.1.6-1.4-2.2-.3-4.5-1.1-4.5-4.8 0-1.1.4-2 1-2.7-.1-.3-.4-1.3.1-2.7 0 0 1-.3 2.8 1A9.7 9.7 0 0 1 12 6.8c.9 0 1.8.1 2.6.4 1.8-1.2 2.8-1 2.8-1 .5 1.4.2 2.4.1 2.7.6.7 1 1.6 1 2.7 0 3.7-2.3 4.5-4.5 4.8.4.3.7 1 .7 1.9V21c0 .3.2.6.7.5A10 10 0 0 0 12 2Z" fill="currentColor"/>'
    else:
        path='<rect x="4" y="4" width="16" height="16" rx="4" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M8 12h8M12 8v8" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>'
    return f'<span class="provider-icon" aria-hidden="true"><svg viewBox="0 0 24 24">{path}</svg></span>'


def _placeholder_provider_button(name: str, label: str) -> str:
    provider=type("PlannedProvider",(),{"name":name,"display_name":label})()
    safe=html.escape(label,quote=True)
    return (f'<button class="provider-btn provider-btn-disabled" type="button" '
            f'onclick="var n=document.getElementById(\'auth-notice\');if(n){{n.textContent=\'Sign-in with {safe} will be available soon. Use email or a configured provider for now.\';n.hidden=false;}}" aria-label="{safe} sign-in coming soon">'
            f'{_provider_icon(provider)}<span>Continue with {safe}</span></button>')


def _provider_buttons(next_path: str = "", *, include_password: bool = True) -> tuple[list[str], bool]:
    providers=list_session_providers()
    if not providers:return [], False
    next_qs=f"&next={html.escape(quote(next_path,safe=''),quote=True)}" if next_path else ""
    buttons=[];has_password=False
    for provider in providers:
        if getattr(provider,"supports_password",False):
            if include_password:
                has_password=True;buttons.append(_render_password_form(provider,next_path))
        else:
            buttons.append(f'<a class="provider-btn" href="/auth/login?provider={html.escape(provider.name,quote=True)}{next_qs}">{_provider_icon(provider)}<span>Continue with {html.escape(provider.display_name,quote=True)}</span></a>')
    configured={str(p.name).lower() for p in providers}
    for name,label in (("google","Google"),("github","GitHub")):
        if name not in configured:buttons.append(_placeholder_provider_button(name,label))
    if has_password:
        buttons.insert(next((i for i,p in enumerate(providers) if getattr(p,"supports_password",False)),len(buttons)),'<div class="divider"><span>Or</span></div>')
    return buttons, has_password


def render_login_html(*, next_path: str = "") -> str:
    buttons,has_password=_provider_buttons(next_path)
    if not buttons:return _EMPTY_HTML
    return (_LOGIN_TEMPLATE%(_BASE_CSS,"\n".join(buttons),_PASSWORD_FORM_SCRIPT if has_password else "")).replace("/ethos-logo.png", _LOGO_SRC)


def _render_password_form(provider,next_path:str)->str:
    pname=html.escape(provider.name,quote=True);safe_next=html.escape(next_path,quote=True) if next_path else ""
    return (f'<form class="provider-form" data-provider="{pname}" autocomplete="on"><p class="form-title">Continue with email</p><input type="hidden" name="next" value="{safe_next}">'
            '<label class="field"><span class="field-label">Email or username</span><input class="field-input" type="text" name="username" placeholder="Enter your email address" autocomplete="username" autocapitalize="none" autocorrect="off" spellcheck="false" required></label>'
            '<label class="field"><span class="field-label">Password</span><input class="field-input" type="password" name="password" placeholder="Password" autocomplete="current-password" required></label>'
            '<div class="form-error" role="alert" hidden></div><button class="button" type="submit">Continue</button></form>')


def render_register_html()->str:
    buttons,_=_provider_buttons(include_password=False)
    provider_markup="\n".join(buttons)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Create account — Ethos</title><style>{_BASE_CSS}.register{{width:min(100%,630px);margin:80px auto 0;text-align:center}}.register .form{{display:grid;gap:14px;margin-top:25px}}.register .field-label{{position:absolute;width:1px;height:1px;overflow:hidden}}</style></head><body><main class="auth-page"><header class="topbar"><a class="brand" href="/login"><img src="/ethos-logo.png" alt="Ethos logo"><span>Ethos</span></a></header><section class="register"><img class="hero-mark" src="/ethos-logo.png" alt=""><h1>Create your account</h1><p class="subtitle">Start creating with Ethos</p><div class="provider-list">{provider_markup}</div><div class="divider"><span>Or</span></div><form class="form" id="register-form"><label class="field"><span class="field-label">Username</span><input class="input" name="username" placeholder="Username" minlength="3" maxlength="64" pattern="[A-Za-z0-9_-]+" required autocomplete="username"></label><label class="field"><span class="field-label">Email</span><input class="input" type="email" name="email" placeholder="Enter your email address" required autocomplete="email"></label><label class="field"><span class="field-label">Password</span><input class="input" type="password" name="password" placeholder="Password" minlength="8" required autocomplete="new-password"></label><div class="error" id="error" role="alert" hidden></div><button class="button" type="submit">Create account</button></form><p class="account-link">Already have an account? <a href="/login">Sign in</a></p></section></main><script>(function(){{var f=document.getElementById('register-form'),e=document.getElementById('error'),b=f.querySelector('button');f.addEventListener('submit',function(ev){{ev.preventDefault();e.hidden=true;b.disabled=true;var d=new FormData(f);fetch('/auth/register',{{method:'POST',headers:{{'Content-Type':'application/json'}},credentials:'same-origin',body:JSON.stringify({{provider:'basic',username:d.get('username'),email:d.get('email'),password:d.get('password')}})}}).then(function(r){{return r.json().then(function(x){{if(!r.ok)throw new Error(x.detail||'Registration failed');location.assign('/login')}})}}).catch(function(x){{e.textContent=x.message==='account already exists'?'Username or email already exists.':x.message;e.hidden=false;b.disabled=false}})}})}})();</script></body></html>""".replace("/ethos-logo.png", _LOGO_SRC)
