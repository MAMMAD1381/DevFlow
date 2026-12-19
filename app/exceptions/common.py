class NotFoundError(Exception):
    def __init__(self, message: str = "a resource Not found"):
        self.message = message
        self.status_code = 404
        super().__init__(self.message)


class BadRequestError(Exception):
    def __init__(self, message: str = "bad request"):
        self.message = message
        self.status_code = 400
        super().__init__(self.message)


class CooldownError(Exception):
    def __init__(
        self,
        message: str = "please wait before requesting another code",
        *,
        retry_after: int = 60,
    ):
        self.message = message
        self.retry_after = max(1, retry_after)
        self.status_code = 429
        super().__init__(self.message)


class ServiceUnavailableError(Exception):
    def __init__(self, message: str = "service temporarily unavailable"):
        self.message = message
        self.status_code = 503
        super().__init__(self.message)
