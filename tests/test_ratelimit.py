import pytest
from starlette.requests import Request

from scamcheck.errors import RateLimitedError
from scamcheck.ratelimit import DAY, RateLimiter, visitor_id


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


def request(peer="10.0.0.1", **headers):
    raw = [(k.replace("_", "-").encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "client": (peer, 1), "headers": raw})


def test_visitor_limit_resets_after_a_day():
    clock = Clock()
    limiter = RateLimiter(2, 100, clock)
    limiter.take("a")
    clock.now += 3600
    limiter.take("a")
    with pytest.raises(RateLimitedError, match="all your checks.*23 hours") as error:
        limiter.take("a")
    assert error.value.retry_after == DAY - 3600
    limiter.take("b")  # Other visitors are unaffected.
    clock.now += DAY - 3600
    limiter.take("a")


def test_site_limit():
    limiter = RateLimiter(5, 2, Clock())
    limiter.take("a")
    limiter.take("b")
    with pytest.raises(RateLimitedError, match="ScamCheck has reached"):
        limiter.take("c")


def test_refused_checks_do_not_use_up_the_site_limit():
    limiter = RateLimiter(1, 2, Clock())
    limiter.take("a")
    for _ in range(5):
        with pytest.raises(RateLimitedError):
            limiter.take("a")
    limiter.take("b")


def test_proxy_header_is_only_trusted_on_render(monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    assert visitor_id(request(cf_connecting_ip="1.2.3.4")) == "10.0.0.1"
    monkeypatch.setenv("RENDER", "true")
    assert visitor_id(request(cf_connecting_ip="1.2.3.4", x_forwarded_for="9.9.9.9")) == "1.2.3.4"


def test_ipv6_addresses_in_one_network_are_one_visitor():
    assert visitor_id(request("2001:db8::1")) == visitor_id(request("2001:db8::ffff:2"))
    assert visitor_id(request("2001:db8::1")) != visitor_id(request("2001:db8:0:1::1"))
