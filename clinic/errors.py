class MinorError(Exception):
    """A small, temporary problem (slow API, timeout). The runtime retries and continues."""


class MajorError(Exception):
    """Wrong data or a broken agent. The runtime disables the agent and sends its chats to people."""


class PermissionDenied(Exception):
    """An agent tried to read data its access policy does not allow."""
