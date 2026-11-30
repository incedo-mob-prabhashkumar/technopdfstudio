"""Typed application errors shared across service boundaries."""


class TechnoPDFError(Exception):
    """Base class for expected application failures."""


class ConfigurationError(TechnoPDFError):
    """Application configuration is malformed or unusable."""


class DocumentError(TechnoPDFError):
    """Base class for document-related failures."""


class DocumentOpenError(DocumentError):
    """A PDF could not be opened or parsed."""


class DocumentWriteError(DocumentError):
    """A document could not be safely written."""


class InvalidPageError(DocumentError):
    """A requested external page number is outside the document."""


class ToolError(TechnoPDFError):
    """Base class for typed tool invocation failures."""


class UnknownToolError(ToolError):
    """No registered tool has the requested name."""


class InvalidToolArgumentsError(ToolError):
    """Tool input does not satisfy its declared schema."""


class ToolExecutionError(ToolError):
    """A registered tool failed during execution."""
