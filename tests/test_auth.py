import hashlib
import hmac
import json
import unittest
from urllib.parse import urlencode
from app.auth import verified_user

def signed(data,token="test"):
    check="\n".join(f"{k}={v}" for k,v in sorted(data.items()))
    key=hmac.new(b"WebAppData",token.encode(),hashlib.sha256).digest()
    return urlencode({**data,"hash":hmac.new(key,check.encode(),hashlib.sha256).hexdigest()})

class AuthTest(unittest.TestCase):
    def setUp(self):
        self.data={"user":json.dumps({"id":123}),"auth_date":"1000","query_id":"test"}
    def test_valid(self):
        self.assertEqual(verified_user(signed(self.data),"test",now=1000),123)
    def test_wrong_token(self):
        with self.assertRaises(ValueError): verified_user(signed(self.data),"wrong",now=1000)
    def test_stale(self):
        with self.assertRaises(ValueError): verified_user(signed(self.data),"test",now=1601)
    def test_duplicate(self):
        with self.assertRaises(ValueError): verified_user(signed(self.data)+"&user=x","test",now=1000)
    def test_tamper(self):
        with self.assertRaises(ValueError): verified_user(signed(self.data).replace("123","456"),"test",now=1000)
    def test_future(self):
        with self.assertRaises(ValueError): verified_user(signed(self.data),"test",now=900)

if __name__=="__main__": unittest.main()
