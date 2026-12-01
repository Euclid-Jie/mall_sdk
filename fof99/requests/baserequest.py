# -*- coding: utf-8 -*-
# 抽象父类

import abc
import hashlib
import threading
import time
import urllib.parse

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


#: (connect, read) 秒；批量拉净值时避免个别请求无限挂起。
DEFAULT_TIMEOUT = (10, 120)

_SESSION_STATE = threading.local()


def get_session() -> requests.Session:
    """返回当前线程的 keep-alive 会话。

    ``requests.get`` 每次调用都会新建连接（TCP + TLS），而按产品逐只拉净值时
    这层开销能占到单次请求的一半以上。这里按线程复用带连接池的 Session：
    既拿到 keep-alive，又不会把同一连接同时交给多个线程。
    """
    session = getattr(_SESSION_STATE, 'session', None)
    if session is None:
        session = requests.Session()
        adapter = HTTPAdapter(
            pool_connections=8,
            pool_maxsize=8,
            max_retries=Retry(
                total=2,
                connect=2,
                read=0,
                backoff_factor=0.3,
                status_forcelist=(502, 503, 504),
                allowed_methods=frozenset({'GET'}),
            ),
        )
        session.mount('https://', adapter)
        session.mount('http://', adapter)
        _SESSION_STATE.session = session
    return session


class BaseRequest(abc.ABC):
    """ 请求抽象父类 """
    _uri = None
    _method = 'GET'
    _headers = None
    _params = None
    _filterer = None
    _sign_params = True
    _url_concat_sign = False
    _timeout = DEFAULT_TIMEOUT

    def __init__(self, appid, appkey, gateway=None):
        self.set_gateway(gateway) \
            .set_appid(appid) \
            .set_appkey(appkey)
        self._debug_info = None

    def do_request(self, use_df=False):
        """ 执行请求 """
        params = self._params if isinstance(self._params, dict) else {}
        params.setdefault("app_id", self._appid)
        params.update({"tm": int(time.time())})
        sign_dict = {
            "app_id": self._appid
        }
        if self._sign_params:
            sign_dict.update(params)

        sign_dict = dict(filter(lambda item: True if item[1] is not None else False, sign_dict.items()))
        params['sign'] = self._make_sign(sign_dict, self._appkey)

        url = urllib.parse.urljoin(self._gateway, self._uri)
        if self._method.upper() == 'POST':
            if self._url_concat_sign:
                url = f"{url}?app_id={self._appid}&sign={params['sign']}"
            res = self._http_post(url, json=params)
        else:
            res = self._http_get(url, params=params)
        if res and self._filterer:
            res = self._filterer(res)

        if use_df:
            try:
                res = pd.DataFrame(res)
            except:
                pass
        return res

    def get_debug_info(self):
        return self._debug_info

    def set_gateway(self, gateway=None):
        self._gateway = gateway if gateway \
            else 'https://mallapi.huofuniu.com'
        self._gateway = self._gateway.rstrip('/')
        return self

    def get_gateway(self):
        return self._gateway

    def set_appid(self, appid):
        self._appid = appid
        return self

    def get_appid(self):
        return self._appid

    def set_appkey(self, appkey):
        self._appkey = appkey
        return self

    def get_appkey(self):
        return self._appkey

    def _make_sign(self, params, sign_key):
        signed_str = ''
        for key in sorted(params):
            if key.lower() == 'sign' \
                    or params[key] is None:
                continue
            signed_str += '&' + key + '=' + \
                          urllib.parse.quote(str(params[key]).encode('utf-8'))
        signed_str = signed_str[1:]
        signed_str += sign_key

        return hashlib.md5(signed_str.encode('utf-8')).hexdigest().lower()

    def _add_param(self, field, value):
        if not self._params:
            self._params = {}
        self._params[field] = value
        return self

    def __setitem__(self, key, value):
        self._add_param(key, value)

    def _add_header(self, field, value):
        if not self._headers:
            self._headers = {}
        self._headers[field] = value
        return self

    def _http_get(self, url, params=None, **kwargs):
        kwargs.setdefault('timeout', self._timeout)
        resp = get_session().get(url, params=params, **kwargs)
        if resp.status_code != 200:
            self._debug_info = {
                'error_code': resp.status_code,
                'msg': resp.text,
                'data': None
            }
            return

        res = resp.json()
        if ('error_code' not in res) \
                or ('msg' not in res) \
                or ('data' not in res):
            self._debug_info = {
                'error_code': 500,
                'msg': resp.text,
                'data': None
            }
            return
        self._debug_info = res
        if res['error_code'] != 0:
            return
        return res['data']

    def _http_post(self, url, json=None, **kwargs):
        kwargs.setdefault('timeout', self._timeout)
        resp = get_session().post(url, json=json, **kwargs)
        if resp.status_code != 200:
            self._debug_info = {
                'error_code': resp.status_code,
                'msg': resp.text,
                'data': None
            }
            return

        res = resp.json()
        if ('error_code' not in res) \
                or ('msg' not in res) \
                or ('data' not in res):
            self._debug_info = {
                'error_code': 500,
                'msg': resp.text,
                'data': None
            }
            return
        self._debug_info = res
        if res['error_code'] != 0:
            return
        return res['data']
