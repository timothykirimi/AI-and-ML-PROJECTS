"""Prediction service (plan 4.6).

Function:  from predict import predict
CLI test:  python predict.py --symptoms fever headache --duration "2 days" --severity moderate
HTTP API:  python predict.py --serve --port 8001      (POST /predict, JSON)

Request  : {"symptoms": ["fever","headache"], "duration": "2 days", "severity": "moderate",
            "description": "optional free text typed by the patient"}
Response : {"status": "success",
            "predictions": [{"disease": "...", "probability": 0.62, "model_version": "1.0"}, ...],
            "disclaimer": "This is not a medical diagnosis."}
Errors   : {"status": "error", "message": "..."}  (HTTP 400/500)
"""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import joblib

MODEL_PATH = Path(__file__).parent / 'trained-models' / 'disease_model.joblib'
DISCLAIMER = ("This is not a medical diagnosis. It is a preliminary screening result and must be "
              "confirmed by a qualified healthcare professional.")
_bundle = None


def _load():
    global _bundle
    if _bundle is None:
        _bundle = joblib.load(MODEL_PATH)
    return _bundle


def predict(payload: dict, top_k: int = 3) -> dict:
    symptoms = [s.strip().lower() for s in payload.get('symptoms', []) if isinstance(s, str) and s.strip()]
    if not symptoms:
        return {'status': 'error', 'message': '"symptoms" must be a non-empty list of strings.'}
    request_input = {
        'symptoms': symptoms,
        'duration': str(payload.get('duration', '') or '')[:100],
        'severity': str(payload.get('severity', '') or '')[:20],
        'description': str(payload.get('description', '') or '')[:2000],
    }
    text = f"{request_input['description']} I have {', '.join(symptoms)}.".strip().lower()
    bundle = _load()
    pipe = bundle['pipeline']
    probs = pipe.predict_proba([text])[0]
    ranked = sorted(zip(pipe.classes_, probs), key=lambda x: x[1], reverse=True)[:top_k]
    return {'status': 'success',
            'request_input': request_input,
            'predictions': [{'disease': str(d), 'probability': round(float(p), 4),
                             'model_version': str(bundle.get('version', '1.0'))} for d, p in ranked],
            'disclaimer': DISCLAIMER}


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.rstrip('/') not in ('', '/predict'):
            return self._send(404, {'status': 'error', 'message': 'Not found'})

        if self.path.rstrip('/') == '/predict':
            return self._send(200, {
                'status': 'ok',
                'service': 'Hospital Disease Prediction API',
                'method': 'POST',
                'endpoint': '/predict',
                'example_request': {
                    'symptoms': ['fever', 'headache'],
                    'duration': '2 days',
                    'severity': 'moderate'
                }
            })

        html = '''<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Hospital Disease Prediction API</title>
<style>body{font-family:Arial,sans-serif;max-width:760px;margin:40px auto;padding:0 20px;line-height:1.5}code,pre{background:#f1f1f1;padding:4px 6px;border-radius:4px}pre{padding:14px;overflow:auto}.ok{color:green}</style>
</head>
<body>
<h1>Hospital Disease Prediction API</h1>
<p class="ok">&#10003; Server is running.</p>
<h2>Available endpoint</h2>
<p><strong>POST</strong> <code>/predict</code></p>
<h3>PowerShell example</h3>
<pre>curl.exe -X POST "http://127.0.0.1:8001/predict" -H "Content-Type: application/json" -d '{"symptoms":["fever","headache"],"duration":"2 days","severity":"moderate"}'</pre>
<h3>Browser/API information</h3>
<p>Open <a href="/predict">/predict</a> to view the API details as JSON.</p>
<p><em>This tool provides preliminary screening only and is not a medical diagnosis.</em></p>
</body></html>'''
        raw = html.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        if self.path.rstrip('/') != '/predict':
            return self._send(404, {'status': 'error', 'message': 'Not found'})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            result = predict(body)
            self._send(200 if result['status'] == 'success' else 400, result)
        except Exception as exc:
            self._send(500, {'status': 'error', 'message': str(exc)})

    def _send(self, code, data):
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--symptoms', nargs='*', default=[])
    ap.add_argument('--duration', default=''); ap.add_argument('--severity', default='')
    ap.add_argument('--serve', action='store_true'); ap.add_argument('--port', type=int, default=8001)
    a = ap.parse_args()
    if a.serve:
        print(f"Serving on http://127.0.0.1:{a.port}/predict")
        HTTPServer(('127.0.0.1', a.port), _Handler).serve_forever()
    else:
        print(json.dumps(predict({'symptoms': a.symptoms, 'duration': a.duration, 'severity': a.severity}), indent=2))
