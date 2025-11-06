
import http.server
import socketserver
import os

PORT = 8000
# 이 스크립트는 상위 폴더(S13P31E109)에서 실행될 것이므로,
# public_docs 경로는 그대로 유지합니다.
DIRECTORY = "FE/backend/uploads"

class CORSRequestHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        # Python 3.7+ 에서는 directory 인자를 바로 전달할 수 있습니다.
        super().__init__(*args, directory=DIRECTORY, **kwargs)

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET')
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate')
        super().end_headers()

# 서버 시작 메시지
print(f"CORS-enabled server starting...")
# Note: os.path.abspath will be relative to the execution directory
print(f"Serving files from directory: '{DIRECTORY}'")
print(f"Access it at: http://localhost:{PORT}")

with socketserver.TCPServer(("", PORT), CORSRequestHandler) as httpd:
    httpd.serve_forever()
