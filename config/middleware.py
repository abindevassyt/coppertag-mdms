class ZeroJSContentSecurityPolicyMiddleware:
    """Enforce the strict Zero-JavaScript mandate via Content-Security-Policy."""

    CSP_HEADER_VALUE = "script-src 'none';"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if "Content-Security-Policy" not in response:
            response["Content-Security-Policy"] = self.CSP_HEADER_VALUE
        else:
            existing = response["Content-Security-Policy"]
            if "script-src" not in existing:
                response["Content-Security-Policy"] = f"{existing.rstrip('; ')}; {self.CSP_HEADER_VALUE}"
        return response
