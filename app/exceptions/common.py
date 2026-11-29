class NotFoundError(Exception):
    def __init__(self, message: str = "a resource Not found"):
        self.message = message
        self.status_code = 404
        super().__init__(self.message)
