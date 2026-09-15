#!/usr/bin/env python3
"""
Simple Telegram polling bot that evaluates math expressions safely.
Usage:
  - Run tests locally: python3 telegram_calc_bot.py --test "2+2"
  - Run as bot (polling): python3 telegram_calc_bot.py
Behavior:
  - /calc <expr>  -> evaluates expr and replies with result
  - message starting with =<expr> -> evaluates expr and replies
"""
import ast
import math
import json
import os
import sys
import time
from urllib import request, parse

# Set TELEGRAM_BOT_TOKEN in the environment; never store the token in source control.
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
API = f"https://api.telegram.org/bot{TOKEN}/"

ALLOWED_NAMES = {k: getattr(math, k) for k in [
    'sin','cos','tan','asin','acos','atan','sqrt','log','log10','exp','pow','floor','ceil','fabs'
]}
ALLOWED_NAMES.update({'pi': math.pi, 'e': math.e})

class EvalVisitor(ast.NodeVisitor):
    def visit(self, node):
        if isinstance(node, ast.Expression):
            return self.visit(node.body)
        return super().visit(node)

    def visit_BinOp(self, node):
        left = self.visit(node.left)
        right = self.visit(node.right)
        op = node.op
        if isinstance(op, ast.Add):
            return left + right
        if isinstance(op, ast.Sub):
            return left - right
        if isinstance(op, ast.Mult):
            return left * right
        if isinstance(op, ast.Div):
            return left / right
        if isinstance(op, ast.Pow):
            return left ** right
        if isinstance(op, ast.Mod):
            return left % right
        if isinstance(op, ast.FloorDiv):
            return left // right
        raise ValueError(f"Unsupported binary op: {op}")

    def visit_UnaryOp(self, node):
        operand = self.visit(node.operand)
        if isinstance(node.op, ast.UAdd):
            return +operand
        if isinstance(node.op, ast.USub):
            return -operand
        raise ValueError("Unsupported unary op")

    def visit_Call(self, node):
        if not isinstance(node.func, ast.Name):
            raise ValueError("Only simple function calls allowed")
        func_name = node.func.id
        if func_name not in ALLOWED_NAMES:
            raise ValueError(f"Function '{func_name}' not allowed")
        args = [self.visit(a) for a in node.args]
        return ALLOWED_NAMES[func_name](*args)

    def visit_Name(self, node):
        if node.id in ALLOWED_NAMES:
            return ALLOWED_NAMES[node.id]
        raise ValueError(f"Name '{node.id}' is not allowed")

    def visit_Constant(self, node):
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError("Only int/float constants allowed")

    # For Python <3.8 compatibility where Num is used
    def visit_Num(self, node):
        return node.n

    def generic_visit(self, node):
        raise ValueError(f"Unsupported expression: {ast.dump(node)}")

def safe_eval(expr: str):
    expr = expr.strip()
    if not expr:
        raise ValueError("Empty expression")
    node = ast.parse(expr, mode='eval')
    visitor = EvalVisitor()
    return visitor.visit(node)

# Minimal Telegram API helpers
def api_request(method, data=None):
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required for Telegram API calls")
    url = API + method
    data_bytes = None
    headers = {'User-Agent': 'telegram-calc-bot/1.0'}
    if data is not None:
        data_bytes = parse.urlencode(data).encode()
    req = request.Request(url, data=data_bytes, headers=headers)
    with request.urlopen(req, timeout=30) as resp:
        return json.load(resp)

def send_message(chat_id, text):
    api_request('sendMessage', {'chat_id': chat_id, 'text': text})

def handle_message(msg):
    if 'text' not in msg:
        return
    text = msg['text'].strip()
    chat_id = msg['chat']['id']
    if text.startswith('/start'):
        send_message(chat_id, 'أنا بوت حاسبة. استخدم /calc <تعبير> أو أرسل =<تعبير>. أمثلة: /calc 2+2 أو =sqrt(2)')
        return
    expr = None
    if text.startswith('/calc'):
        parts = text.split(None, 1)
        if len(parts) == 1:
            send_message(chat_id, 'أعطني تعبيراً بعد /calc')
            return
        expr = parts[1]
    elif text.startswith('='):
        expr = text[1:]
    else:
        return  # ignore other messages
    try:
        result = safe_eval(expr)
        send_message(chat_id, str(result))
    except Exception as e:
        send_message(chat_id, 'خطأ: ' + str(e))

def poll_loop():
    offset = None
    while True:
        try:
            params = {'timeout': 30}
            if offset:
                params['offset'] = offset
            url = API + 'getUpdates?' + parse.urlencode(params)
            with request.urlopen(url, timeout=40) as resp:
                data = json.load(resp)
            if not data.get('ok'):
                time.sleep(1)
                continue
            for upd in data.get('result', []):
                offset = upd['update_id'] + 1
                if 'message' in upd:
                    try:
                        handle_message(upd['message'])
                    except Exception:
                        pass
        except KeyboardInterrupt:
            break
        except Exception:
            time.sleep(1)

if __name__ == '__main__':
    if len(sys.argv) >= 2 and sys.argv[1] == '--test':
        expr = ' '.join(sys.argv[2:]) if len(sys.argv) > 2 else '2+2'
        try:
            print('expr:', expr)
            print('result:', safe_eval(expr))
            sys.exit(0)
        except Exception as e:
            print('error:', e)
            sys.exit(2)
    else:
        print('Starting polling bot (CTRL-C to stop). Use /calc or =expr')
        poll_loop()
