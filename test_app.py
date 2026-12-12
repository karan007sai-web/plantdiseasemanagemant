import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import app

SAMPLE = dict(is_leaf=True, plant_name='Tomato', health_status='Diseased',
              disease_name='Early Blight', confidence='High', symptoms=['Spots'],
              possible_causes=['Fungal infection'], treatment=['Seek advice'], prevention=['Check leaves'])


def response(data):
    return io.BytesIO(json.dumps({'candidates':[{'content':{'parts':[{'text':json.dumps(data)}]}}]}).encode())


def photo(fmt='PNG'):
    buf = io.BytesIO()
    Image.new('RGB', (100, 100), 'green').save(buf, fmt)
    buf.seek(0)
    return buf


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(app, 'DATA', Path(tmp.name)))
        self.enterContext(patch.dict('os.environ', VISION_API_KEY='test-only', VISION_MODEL='test'))
        self.call = self.enterContext(patch('vision.urlopen'))
        app.initialize()
        self.client = app.app.test_client()
        self.client.environ_base['HTTP_X_LEAF_APP'] = '1'

    def upload(self, data=None, name='../../leaf.png'):
        return self.client.post('/analyze', data={'image':(data or photo(), name)})

    def test_pages(self):
        for url in ['/', '/about', '/history', '/static/js/script.js', '/static/css/style.css']:
            with self.client.get(url) as r:
                self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get('/result/99').status_code, 404)

    def test_validation(self):
        self.assertEqual(self.client.post('/analyze').status_code, 400)
        for data, name in [(photo(), 'a.exe'), (photo(), 'a.jpg'), (io.BytesIO(b'bad'), 'x.png')]:
            self.assertEqual(self.upload(data, name).status_code, 400)
        self.assertEqual(self.upload(io.BytesIO(b'x'*(app.LIMIT+1))).status_code, 413)
        self.call.assert_not_called()

    def test_reject(self):
        self.call.return_value = response({'is_leaf':False, **dict.fromkeys(app.vision.FIELDS,''),
                                          **dict.fromkeys(app.vision.LISTS,[])})
        self.assertEqual(self.upload().json['error'], app.NONLEAF)
        self.assertEqual(self.client.get('/result/1').status_code, 404)

    def test_errors(self):
        self.call.side_effect = [TimeoutError(), response({}), io.BytesIO(b'broken')]
        for _ in range(3):
            self.assertEqual(self.upload().status_code, 503)
        with patch.dict('os.environ', VISION_API_KEY=''):
            self.assertEqual(self.upload().status_code, 503)

    def test_report(self):
        self.call.return_value = response(SAMPLE)
        url = self.upload(photo('JPEG'), 'leaf.jpeg').json['url']
        self.assertIn('inlineData', json.loads(self.call.call_args.args[0].data)['contents'][0]['parts'][1])
        for page in [url, '/history']:
            self.assertIn(b'Early Blight', self.client.get(page).data)
        with self.client.get('/image/1') as img:
            self.assertEqual(img.mimetype, 'image/jpeg')
        original = self.client.post('/translate/1/en').json
        self.assertEqual(self.call.call_count, 1)
        for lang, name in zip(['kn','hi','ta','te'], ['ಟೊಮೇಟೊ','टमाटर','தக்காளி','టమాటా']):
            self.call.return_value = response(dict(original, plant_name=name))
            self.assertEqual(self.client.post('/translate/1/'+lang).json['plant_name'], name)
            self.assertNotIn(b'inlineData', self.call.call_args.args[0].data)
        self.assertEqual(self.client.post('/translate/1/en').json, original)

    def test_uncertain(self):
        self.call.return_value = response(dict(SAMPLE, confidence='Low'))
        self.upload()
        self.assertEqual(self.client.post('/translate/1/en').json['disease_name'], 'Uncertain')

    def test_public_isolation(self):
        with patch.dict(app.app.config, PUBLIC_APP=True):
            self.call.return_value = response(SAMPLE)
            self.assertEqual(self.upload().status_code, 200)
            self.assertIn(b'Tomato', self.client.get('/history').data)
            other = app.app.test_client()
            self.assertNotIn(b'Tomato', other.get('/history').data)
            for url in ['/result/1', '/image/1']:
                self.assertEqual(other.get(url).status_code, 404)
            self.assertEqual(other.post('/translate/1/hi', headers={'X-Leaf-App':'1'}).status_code, 404)

    def test_rate_limit(self):
        with patch.dict(app.app.config, PUBLIC_APP=True):
            app.requests_window.clear()
            self.call.return_value = response(SAMPLE)
            self.upload()
            for _ in range(4):
                self.assertNotEqual(self.client.post('/translate/1/hi').status_code, 429)
            self.assertEqual(self.upload().status_code, 429)
            app.requests_window.clear()
