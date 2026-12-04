import ipaddress
import socket
import time
from urllib.parse import urljoin, urlsplit

import requests
from protego import Protego

from .sources import canonical


class AccessError(ValueError):
    pass


class Closed(AccessError):
    pass


class Client:
    agent = "InternshipRadar/1.0"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = self.agent
        self.rules = {}
        self.last = {}

    def public(self, url):
        host = urlsplit(canonical(url)).hostname
        if not all(ipaddress.ip_address(r[4][0]).is_global for r in socket.getaddrinfo(host, 443)):
            raise AccessError("Non-public destination")

    def get(self, url, robots=True, depth=0):
        if depth > 5:
            raise AccessError("Too many redirects")
        self.public(url)
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if robots and base not in self.rules:
            try:
                policy = self.get(base + "/robots.txt", False).text
            except Closed:
                policy = ""
            self.rules[base] = Protego.parse(policy)
        rule = self.rules.get(base)
        if robots and rule and not rule.can_fetch(url, self.agent):
            raise AccessError("Access restricted by robots.txt")
        delay = max(0.5, (rule.crawl_delay(self.agent) if rule else 0) or 0)
        if delay > 30:
            raise AccessError("Crawl delay exceeds run budget")
        for attempt in range(2):
            time.sleep(max(0, self.last.get(base, 0) + delay - time.monotonic()))
            self.last[base] = time.monotonic()
            response = self.session.get(url, allow_redirects=False, timeout=(5, 15), stream=True)
            with response:
                if response.is_redirect:
                    return self.get(urljoin(url, response.headers["Location"]), robots, depth + 1)
                if response.status_code in (404, 410):
                    raise Closed("Page removed")
                if response.status_code in (502, 503, 504) and not attempt and "Retry-After" not in response.headers:
                    continue
                response.raise_for_status()
                body = bytearray()
                for data in response.iter_content(65536):
                    body.extend(data)
                    if len(body) > 32_000_000:
                        raise AccessError("Response exceeds size limit")
                response._content = bytes(body)
                response.encoding = "utf-8"
                return response
        raise AccessError("Temporary server failure")

