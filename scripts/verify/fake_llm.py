# 검증용 가짜 OpenAI 호환 서버 (포트 18082). 모델 이름에 따라 내부 정보가 든 오류를 돌려준다.
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SECRET = 'SECRET-LEAK upstream http://10.9.8.7:1234/v1 key sk-LEAK-0000 model internal-gpt'
# err-json/err-text/err-sse: HTTP 오류 상태로 원문을 준다.  err-midstream/err-finish/err-rawline/err-200json: HTTP 200 안에서 원문을 준다
MODELS = ['ok-model', 'err-json', 'err-text', 'err-sse', 'err-midstream', 'err-finish', 'err-rawline', 'err-200json']


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def reply(self, code, body, ctype='application/json'):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def do_GET(self):
        if self.path.rstrip('/').endswith('/models'):
            return self.reply(200, {'object': 'list', 'data': [{'id': m, 'object': 'model', 'owned_by': 'fake'} for m in MODELS]})
        self.reply(404, {'error': {'message': SECRET}})

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        try:
            body = json.loads(self.rfile.read(n) or b'{}')
        except Exception:
            body = {}
        model = body.get('model', '')
        stream = bool(body.get('stream'))
        if 'embeddings' in self.path or 'responses' in self.path:
            return self.reply(500, {'error': {'message': SECRET, 'type': 'server_error'}})
        if model == 'err-json':
            return self.reply(500, {'error': {'message': SECRET, 'type': 'server_error'}})
        if model == 'err-text':
            return self.reply(502, ('<html>' + SECRET + '</html>').encode(), 'text/html')
        if model == 'err-sse':
            return self.reply(400, ('data: ' + json.dumps({'error': {'message': SECRET}}) + '\n\n').encode(), 'text/event-stream')
        if stream:
            chunks = []
            for w in ['안녕', '하세요']:
                chunks.append('data: ' + json.dumps({'id': 'c1', 'object': 'chat.completion.chunk', 'model': model, 'choices': [{'index': 0, 'delta': {'content': w}}]}) + '\n\n')
            if model == 'err-midstream':
                chunks.append('data: ' + json.dumps({'error': {'message': SECRET}}) + '\n\n')
            elif model == 'err-finish':
                # 0.14.1 부터 finish_reason == 'error' 도 오류로 처리된다
                chunks.append('data: ' + json.dumps({'id': 'c1', 'object': 'chat.completion.chunk', 'model': model, 'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'error', 'error': {'message': SECRET}}]}) + '\n\n')
            elif model == 'err-rawline':
                # SSE 의 data: 접두 없이 JSON 한 줄로 오는 오류
                chunks.append(json.dumps({'error': {'message': SECRET}}) + '\n\n')
            else:
                chunks.append('data: ' + json.dumps({'id': 'c1', 'object': 'chat.completion.chunk', 'model': model, 'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}]}) + '\n\n')
            chunks.append('data: [DONE]\n\n')
            return self.reply(200, ''.join(chunks).encode(), 'text/event-stream')
        if model in ('err-200json', 'err-finish'):
            # 비스트리밍: 200 본문 안의 error / finish_reason == 'error'
            if model == 'err-200json':
                return self.reply(200, {'error': {'message': SECRET, 'type': 'server_error'}})
            return self.reply(200, {'id': 'c1', 'object': 'chat.completion', 'model': model, 'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': '안녕'}, 'finish_reason': 'error', 'error': {'message': SECRET}}]})
        return self.reply(200, {'id': 'c1', 'object': 'chat.completion', 'model': model, 'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': '안녕하세요'}, 'finish_reason': 'stop'}], 'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}})


ThreadingHTTPServer(('0.0.0.0', 18082), H).serve_forever()
