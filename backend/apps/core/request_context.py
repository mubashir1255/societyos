from contextvars import ContextVar

request_ip = ContextVar("habitat_request_ip", default=None)
