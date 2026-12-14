class ForgeCodeError(Exception):
    """Base exception for ForgeCode application errors."""

    status_code = 400
    code = "forgecode_error"


class ConfigurationError(ForgeCodeError):
    status_code = 500
    code = "configuration_error"


class ModelGatewayError(ForgeCodeError):
    status_code = 502
    code = "model_gateway_error"


class WorkspaceError(ForgeCodeError):
    status_code = 400
    code = "workspace_error"


class WorkspaceAccessError(WorkspaceError):
    status_code = 403
    code = "workspace_access_denied"


class ApprovalRequiredError(ForgeCodeError):
    status_code = 409
    code = "approval_required"
