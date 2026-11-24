"""Exceções tipadas. O grafo converte cada uma em pausa por tempo, nova tentativa ou intervenção humana."""
from __future__ import annotations


class ExamflowError(Exception):
    pass


class ConfigError(ExamflowError):
    """Configuração ou arquivo de prompt ausente/inválido (nível desconhecido, prompt de plano que não existe...)."""


class PauseUntil(ExamflowError):
    """Pausa por tempo (cota/limite). O item retoma sozinho quando `resume_at` (epoch) passar."""

    def __init__(self, resume_at: float, reason: str, service: str = ""):
        super().__init__(reason)
        self.resume_at = resume_at
        self.reason = reason
        self.service = service


class WebError(ExamflowError):
    def __init__(self, message: str, service: str = "", shot: str | None = None):
        super().__init__(message)
        self.service = service
        self.shot = shot


class LoginRequired(WebError):
    pass


class CaptchaDetected(WebError):
    pass


class SelectorFailed(WebError):
    pass


class ResponseTimeout(WebError):
    pass


class WebLimitReached(WebError):
    def __init__(self, message: str, service: str = "", resume_at: float = 0.0, shot: str | None = None):
        super().__init__(message, service, shot)
        self.resume_at = resume_at


class GeminiError(ExamflowError):
    pass


class FormsAuthError(ExamflowError):
    pass


class FormsTransient(ExamflowError):
    def __init__(self, message: str, retry_after: float = 60.0):
        super().__init__(message)
        self.retry_after = retry_after


class FormsRejected(ExamflowError):
    pass
