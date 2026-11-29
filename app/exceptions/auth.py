class InvalidCredentialsError(Exception):
    def __init__(self, message: str = "invalid credentials"):
        self.message = message
        self.status_code = 401
        super().__init__(message)


class DuplicateValueError(Exception):
    def __init__(self, message: str = "value already exists"):
        self.message = message
        self.status_code = 409
        super().__init__(message)


class NotAuthorizedError(Exception):
    def __init__(self, message: str = "not authorized"):
        self.message = message
        self.status_code = 403
        super().__init__(message)
