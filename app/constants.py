"""Fixed lists used across the app. Changing the approval chain is a change to one list."""

# Roles a user can have.
DESIGNER = "designer"
DESIGN_LEAD = "design_lead"
BRAND_MANAGER = "brand_manager"
REGULATORY = "regulatory"
QUALITY = "quality"
PRINT_VENDOR = "print_vendor"
ADMIN = "admin"

ROLES = [DESIGNER, DESIGN_LEAD, BRAND_MANAGER, REGULATORY, QUALITY, PRINT_VENDOR, ADMIN]

# Rule 4: the order in which a version must be approved before it is ready to print.
APPROVAL_ORDER = [DESIGN_LEAD, BRAND_MANAGER, REGULATORY, QUALITY, PRINT_VENDOR]

# Life of one artwork version.
class VersionStatus:
    CHECKING = "CHECKING"                    # uploaded, automated check running
    IN_REVIEW = "IN_REVIEW"                  # waiting on one of the approvers
    CHANGES_REQUESTED = "CHANGES_REQUESTED"  # someone rejected it; back to design
    READY_TO_PRINT = "READY_TO_PRINT"        # all five approvals done
    SUPERSEDED = "SUPERSEDED"                # a newer version was uploaded


# Life of one approval step on a version.
class StepStatus:
    WAITING = "WAITING"      # an earlier step is not done yet
    ACTIVE = "ACTIVE"        # it is this role's turn now
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"  # the version was rejected earlier or superseded
