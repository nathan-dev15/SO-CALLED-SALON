from app.core.schemas import Input, Name, Phone, Text


class SalonChanges(Input):
    """The business, plus the city and area of its primary branch."""

    name: Name = None
    address: Text = None
    phone: Phone = None
    city: Text = None
    area: Text = None
    description: Text = None


class BranchChanges(SalonChanges):
    pass


class NewBranch(BranchChanges):
    name: Name
