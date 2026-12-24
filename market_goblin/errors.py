class LoadError(Exception):
    """A problem with the input files that the user can act on."""


class WrongDate(LoadError):
    """The file is readable but belongs to another day."""
