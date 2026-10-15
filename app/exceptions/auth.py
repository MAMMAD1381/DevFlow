class InvalidCredentialsError(Exception):
    pass


class IntegrityError(Exception):
    def __init__(self, message: str="value already exists"):
        self.message = message
        super().__init__(message)
    pass