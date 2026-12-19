"""Exception hierarchy so the loop can tell recoverable failures from fatal ones."""


class PipelineError(RuntimeError):
    """Base class for expected, per-sample failures."""


class GenerationError(PipelineError):
    """Model output could not be turned into a usable HTML file."""


class JudgeError(PipelineError):
    """Judge output was missing or invalid."""


class RenderError(PipelineError):
    """Headless browser failed to render the HTML."""


class BudgetExceeded(PipelineError):
    """Per-sample or per-run cost cap reached."""


class LLMError(PipelineError):
    """API call failed after retries (rate limit, overload, bad request...)."""


class LLMAuthError(LLMError):
    """Missing/invalid API key or permissions. Fatal: continuing would just fail every sample."""
